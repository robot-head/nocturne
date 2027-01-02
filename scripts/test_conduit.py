"""Data pressure, viewport protocol, shared pages and structured GlassTerm readers."""
from dataclasses import replace
import fcntl
import os
import struct
import tempfile
import unittest
from unittest.mock import patch

import conduit as c


class ConduitTest(unittest.TestCase):
    def test_data_pressure_and_secure_attention(self):
        with c.Session() as session, c.DataLane(1) as lane:
            lane.post(c.TEXT, b"engaged")
            with self.assertRaises(BlockingIOError):
                lane.post(c.TEXT, b"wait")
            with lane.receive() as frame:
                self.assertEqual(frame.sequence, 1)
                self.assertTrue(frame.data.readonly)
                with self.assertRaises(BlockingIOError):
                    lane.close()
                with self.assertRaises(BlockingIOError):
                    lane.post(c.TEXT, b"wait")
                session.request(c.Operation.ATTENTION)
                self.assertEqual(session.flags, 4)
                with self.assertRaises(ValueError):
                    session.request(c.Operation.RESUME)
                self.assertEqual(frame.data, b"engaged")
            with self.assertRaises(ValueError):
                bytes(frame.data)
            self.assertEqual(lane.post(c.TEXT, b""), 2)
            with lane.receive() as frame:
                self.assertEqual(frame.data.nbytes, 0)
        self.assertEqual(session.flags, 8)

    def test_prompt_correspondence(self):
        with c.Session() as s:
            s.request(c.Operation.RESIZE, c.viewport(117, 45))
            self.assertEqual(s.dimensions, (117, 45))
            with self.assertRaises(ValueError):
                s.request(c.Operation.SUSPEND, number=1)
            ticket = s.request(c.Operation.PROMPT)
            with self.assertRaises(ValueError):
                s.request(c.Operation.APPROVE, ticket-1)
            self.assertEqual(s.flags, 2)
            s.request(c.Operation.DECLINE, ticket)
            self.assertEqual(s.flags, 32)
            s.request(c.Operation.SUSPEND)
            self.assertEqual(s.flags, 1)
            s.request(c.Operation.RESUME)
            self.assertEqual(s.flags, 0)

    def test_quarantine_is_streaming(self):
        raw = b'a\x1b]52;c;abc\x07b\x1b[2Jc\x1bPunknown\x1b\\d\x9dtest\x9ce\x9b1mf\n'
        for cut in range(len(raw)+1):
            shim = c.Legacy()
            self.assertEqual(shim.feed(raw[:cut])+shim.feed(raw[cut:]), b"abcdef\n")
        with c.DataLane(1) as lane:
            for bad in (raw, b"\x7f", b"\xff", b"\xc0\x80", b"\xed\xa0\x80", b"\xf4\x90\x80\x80",
                        b"\xe2\x80\xae", b"\xc2\x9b", b"abc\x00"):
                with self.assertRaises(ValueError):
                    lane.post(c.TEXT, bad)
            valid = "é ☆ 🐈\tCJK 文字\n".encode()
            lane.post(c.TEXT, valid)
            with lane.receive() as frame:
                self.assertEqual(frame.data, valid)

    @unittest.skipUnless(c._HAS_MEMFD, "requires Linux file seals")
    def test_shared_descriptor_lifetime(self):
        fd = os.memfd_create("producer", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
        with os.fdopen(fd, "wb", buffering=0) as producer, c.DataLane() as lane:
            producer.write(b"source")
            schema = c.SCHEMA[c.TEXT]
            header = c.Descriptor(c.TEXT, 0, schema, 6).encode()
            with self.assertRaises(ValueError):
                lane.offer(header, fd, schema)
            fcntl.fcntl(fd, c.ADD_SEALS, c.SEALS)
            with self.assertRaises(PermissionError):
                os.pwrite(fd, b"X", 0)
            for wrong in (header[:-1], header[:-1]+b"X", b"BAD!"+header[4:]):
                with self.assertRaises(ValueError):
                    lane.offer(wrong, fd, schema)
            with self.assertRaises(ValueError):
                lane.offer(header, fd, 1)
            lane.offer(header, fd, schema)
            producer.close()
            with lane.receive() as frame:
                self.assertEqual(frame.data, b"source")

    @patch.object(c, "_HAS_MEMFD", False)
    def test_private_snapshot(self):
        with tempfile.TemporaryFile() as producer, c.DataLane(1) as lane:
            producer.write(b"source")
            producer.flush()
            schema = c.SCHEMA[c.TEXT]
            header = c.Descriptor(c.TEXT, 0, schema, 6).encode()
            fd = producer.fileno()
            with self.assertRaisesRegex(ValueError, "unfinished"):
                lane.offer(header, fd, schema)
            os.fchmod(fd, 0o400)
            with patch("os.pread", return_value=b"short"), self.assertRaisesRegex(ValueError, "incomplete"):
                lane.offer(header, fd, schema)
            lane.offer(header, fd, schema)
            self.assertEqual(producer.tell(), 6)
            producer.seek(0)
            producer.write(b"change")
            producer.truncate(0)
            with lane.receive() as frame:
                self.assertTrue(frame.data.readonly)
                self.assertEqual(frame.data, b"source")
            lane.post(c.TEXT, b"")
            with lane.receive() as frame:
                self.assertEqual(frame.data, b"")
        self.check_retained_table()

    def test_grid(self):
        columns = 4, 7, 8
        rows = [(i, i%3, 75-i) for i in range(51)]
        page = c.tiled(columns, rows)
        with c.DataLane() as lane:
            for invalid in (c.tiled((1, 1, 2), rows), c.tiled((1, 0, 2), rows),
                            page[:-1]+b"x", page[:-1]):
                with self.assertRaises(ValueError):
                    lane.post(c.TABLE, invalid, len(rows), schema=77)
            lane.post(c.TABLE, page, len(rows), schema=77)
            with lane.receive() as frame:
                with self.assertRaises(ValueError):
                    c.Table(frame, (7, 4, 8))
                grid = c.Table(frame, columns)
                expected = sorted(range(51), key=lambda i: i%3)
                self.assertEqual(grid.order(1), expected)
                self.assertEqual(grid.order(2, True), list(range(51)))
                self.assertEqual([grid.get(i, 0) for i in expected], expected)
                with self.assertRaises(IndexError):
                    grid.get(51, 0)
                self.assertEqual(frame.data, page)

    def test_retain_only_live_tables(self):
        self.check_retained_table()

    def check_retained_table(self):
        with c.DataLane(1) as lane, c.DataLane(1) as other:
            lane.post(c.TABLE, c.tiled((1,), [(12,)]), 1, schema=17)
            with lane.receive() as source:
                with self.assertRaises(ValueError), other.retain_table(source):
                    pass
                with self.assertRaises(ValueError), lane.retain_table(replace(source)):
                    pass
                kept = self.enterContext(lane.retain_table(source))
                self.assertTrue(kept.data.readonly)
                self.assertEqual(kept.data, source.data)
                self.assertIsNot(kept.data.obj, source.data.obj)
            with self.assertRaises(ValueError):
                bytes(source.data)
            lane.post(c.TEXT, b"text")
            with lane.receive() as text:
                for invalid in (text, source, kept):
                    with self.assertRaises(ValueError), lane.retain_table(invalid):
                        pass
            with self.assertRaises(ValueError), lane.retain_table(source):
                pass
        self.assertEqual(c.Table(kept, (1,)).get(0, 0), 12)

    def test_structured(self):
        with c.DataLane() as lane:
            diag = struct.pack("<IIQQQ", 3, 4, 5, 123, 0)
            line = struct.pack("<I4B4I", 1, 30, 90, 120, 255, 1, 3, 4, 9)
            with self.assertRaises(ValueError):
                lane.post(c.DIAG, diag[:-1]+b"x", 1)
            with self.assertRaises(ValueError):
                lane.post(c.PATHS, line[:-1]+b"x", 1)
            lane.post(c.DIAG, diag, 1)
            lane.post(c.PATHS, line, 1)
            with lane.receive() as frame:
                self.assertEqual(list(frame.diagnostics()), [{"code": 3, "start": 5, "end": 9,
                                                            "undo": 123, "context": "Redacted"}])
            with lane.receive() as frame:
                self.assertEqual(list(frame.paths()), [(1, 30, 90, 120, 255, 1, 3, 4, 9)])

    def test_native_slice_borrow(self):
        scratch = bytearray(b"abc")
        with memoryview(scratch).toreadonly() as view:
            with self.assertRaisesRegex(ValueError, "overlapping"):
                c.data_engine().call("quarantine", view, scratch, 0)
        # Released, including on the exception path.
        scratch.append(65)


if __name__ == "__main__":
    unittest.main(verbosity=2)

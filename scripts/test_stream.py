from io import BytesIO
import json
import unittest

import conduit
from prism_columns import Batch, Layout
from prism_schema import CliDiag
from prism_stream import Stream, Terminal, concat, diagnostic
from prism_wire import inspect


class Console(BytesIO):
    def isatty(self):
        return True


class Streams(unittest.TestCase):
    def test_masked_grid_and_file(self):
        layout = Layout(("path", "id", "mode"), frozenset({"path"}))
        rows = [dict(path='file\x1b]control', id=i, mode=i % 16) for i in range(34)]
        batch = Batch.from_rows(layout, rows).where("mode", "ge", 15).project(("id", "path"))
        stream = Stream(batch.layout, [batch])
        with conduit.DataLane(1) as lane:
            console, file = Console(), BytesIO()
            Terminal(lane, console, console)(stream)
            Terminal(lane, file, console)(stream)
            self.assertEqual(console.getvalue().splitlines()[0], b"id\tpath")
            self.assertNotIn(b"\x1b", console.getvalue()+file.getvalue())
            expected = [dict(id=r["id"], path=r["path"]) for r in rows if r["mode"] == 15]
            self.assertEqual([json.loads(r) for r in file.getvalue().splitlines()], expected)
            self.assertEqual(json.loads(stream.wire({"format": "json"}).data), expected)
            self.assertEqual(len(list(concat(batch.layout, [stream]*2).rows())), 4)
            with self.assertRaises(CliDiag):
                stream.freeze(lambda: None, limit=10)

    def test_tty(self):
        payload = Stream.raw(b"abc\x1b[2Jdef")
        with conduit.DataLane() as lane:
            tty, pipe = Console(), BytesIO()
            with self.assertRaises(CliDiag):
                Terminal(lane, tty, tty)(payload)
            self.assertEqual(tty.getvalue(), b"")
            Terminal(lane, pipe, tty)(payload)
            self.assertEqual(pipe.getvalue(), payload.data)
        with self.assertRaises(CliDiag):
            payload.checked_legacy()
        self.assertEqual(Stream.raw(b"").checked_legacy().data, b"")

    def test_diag(self):
        error = CliDiag("E_PATH", 13, "bad path", undo=45)
        with conduit.DataLane() as lane:
            tty, pipe = Console(), BytesIO()
            Terminal(lane, tty, tty).error(error)
            Terminal(lane, pipe, pipe, machine=True).error(error)
            self.assertIn(b"vesh undo 45", tty.getvalue())
            self.assertEqual(json.loads(pipe.getvalue()), error.row())
        self.assertEqual(list(diagnostic(error).rows()), [error.row()])
        self.assertEqual(list(diagnostic(None).rows()), [])

    def test_frames(self):
        rows = Stream.table(Layout(("x",)), [dict(x=42)]*19)
        packet = rows.wire({"format": "frame"})
        self.assertEqual(inspect(packet.data)["rows"], 19)
        self.assertEqual(list(packet.wire({"format": "inspect"}).rows())[0]["schema"],
                         rows.layout.schema)
        self.assertEqual(Stream.raw(b"XYZ").wire({"format": "hex"}).data, b"58595a")
        self.assertEqual(Stream.raw(b"2a").wire({"format": "unhex"}).data, b"*")


if __name__ == "__main__":
    unittest.main(verbosity=2)

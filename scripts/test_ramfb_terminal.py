"""Exercise the actual native renderer and the script-to-PNG boundary."""
from hashlib import sha256
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

from conduit import Descriptor, TABLE, PATHS, SCHEMA
from prism_scan import MATCH
from rv64 import SPLASH
from test_conduit_plot import expected
import terminal_boot as term


def grid_packet(rows):
    """Encode the hosted Prism match schema independently of the guest."""
    page = bytearray(416)
    struct.pack_into("<4Q", page, 0, 3, *MATCH.ids)
    for index, row in enumerate(rows):
        for column, value in enumerate(row):
            struct.pack_into("<Q", page, 32+128*column+8*index, value)
    return Descriptor(TABLE, len(rows), MATCH.schema, len(page)).encode()+page


def plot_packet(values):
    records = expected(values, len(values))
    page = b"".join(struct.pack("<I4B4I", *record) for record in records)
    return Descriptor(PATHS, len(records), SCHEMA[PATHS], len(page)).encode()+page


def folio_packet(text, caret, undo=0, redo=0, revision=0, warning=0):
    return struct.pack("<4sBBHHHHHQ", b"NFE1", 5, warning, len(text), caret, undo, redo, 0, revision)+text


FOLIO_CLOSE = b"NFE1\x06"+bytes(19)


def reader_packet(rows, size, *, page=1, pages=1, origin=b""):
    return (struct.pack("<4sBBHHHHHQ", b"NLR1", 7, 2 if origin else 1, page, pages,
                        len(origin), len(rows), 0, size)+origin+rows)


class Renderer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = term.renderer()
        cls.art = term.ART.read_bytes()

    def setUp(self):
        self.frame = bytearray(2 << 20)
        self.assertEqual(self.engine.call("start", self.frame, self.art, 1, 0), 1)

    def feed(self, state, value):
        return self.engine.call("feed", self.frame, self.art, state, value)

    def present(self, state, packet):
        return self.engine.call("present", self.frame, self.art, state, packet)

    def test_packets(self):
        before = bytes(self.frame)
        state = 1
        for data, height in ((grid_packet([(0, 3, 1), (2, 3, 1), (5, 3, 2)]), 5),
                             (plot_packet([7]), 12), (plot_packet([1, 0, 1, 4]), 12),
                             (grid_packet([(i*2, 2, i+1) for i in range(16)]), 18),
                             (plot_packet([0]*32), 12)):
            last = bytes(self.frame)
            row = (state-1)//96
            state = self.present(state, data)
            self.assertEqual(state, 1+96*min(row+height, 24))
            self.assertNotEqual(last, self.frame)
            self.assertEqual(self.feed(state, 62), state+1)
            state = self.feed(state+1, 10)
        for row in range(512):
            lo = row*4096
            if 56 <= row < 456:
                self.assertEqual(before[lo:lo+96], self.frame[lo:lo+96])
                lo += 792*4
            self.assertEqual(before[lo:(row+1)*4096], self.frame[lo:(row+1)*4096])

    def test_packet_refusal(self):
        before = bytes(self.frame)
        grid = grid_packet([(1, 2, 1), (4, 2, 2)])
        plot = plot_packet([1, 3, 0])
        for state in (0, 2, 96, 2401, 4096+96, 2**64-1):
            self.assertEqual(self.present(state, grid), 0)
        for data in (b"", grid[:24], grid[:-1], plot+b"\0", plot_packet([1])*33,
                     grid_packet([]), grid_packet([(0, 0, 1)]), grid_packet([(4095, 2, 1)]),
                     grid_packet([(0, 2, 2)]), grid_packet([(1, 2, 1), (1, 2, 1)]),
                     grid_packet([(1, 2, 1), (2, 3, 1)]), grid_packet([(1, 2, 1), (2, 2, 3)])):
            self.assertEqual(self.present(2305, data), 0)
        for data, positions in ((grid, [0, 4, 6, 14, 18, 22, 24, 32, 40, 48, 72, 200, 328]),
                                (plot, [0, 6, 14, 18, 23, 24, 28, 32, 40, 72, 76, 80, 91])):
            for at in positions:
                changed = bytearray(data)
                changed[at] ^= 1
                with self.subTest(at=at, kind=data[4]):
                    self.assertEqual(self.present(2305, bytes(changed)), 0)
        self.assertEqual(before, self.frame)

    def test_folio(self):
        original = bytes(self.frame)
        data = b"a"*86+b"\n"+b"x\n"*18+"é".encode()
        state = self.present(1, folio_packet(data, 86))
        self.assertEqual(state, 8193)
        first = bytes(self.frame)
        self.assertNotEqual(first, original)
        self.assertEqual(self.present(state, folio_packet(data, len(data))), state)
        last = bytes(self.frame)
        self.assertNotEqual(first, last)
        for byte in b"echo\n\b\r":
            self.assertEqual(self.feed(state, byte), state)
        self.assertEqual(last, self.frame)
        for packet in (FOLIO_CLOSE[:-1], FOLIO_CLOSE[:-1]+b"!", grid_packet([(0, 1, 1)]),
                       folio_packet(data, len(data)-1), folio_packet(b"x", 2),
                       folio_packet(b"\xff", 0), folio_packet(b"x"*4097, 4097),
                       folio_packet(b"", 0, 128, 1, 129), folio_packet(data, 1, 2, 0, 1),
                       folio_packet(b"", 0, warning=4)):
            self.assertEqual(self.present(state, packet), 0)
        self.assertEqual(last, self.frame)
        self.assertEqual(self.present(state, FOLIO_CLOSE), 1)
        self.assertEqual(self.frame, original)
        self.assertEqual(self.present(1, FOLIO_CLOSE), 0)
        for invalid in (2, 8192, 8194, 8193+3*96):
            self.assertEqual(self.present(invalid, folio_packet(b"", 0)), 0)
        self.assertEqual(self.present(2305, folio_packet(b"x"*4096, 4096)), 8193+2*96)
        self.assertEqual(self.present(8193+2*96, FOLIO_CLOSE), 193)

    def test_reader(self):
        row = b"\1example\n"
        frame = reader_packet(row, 7)
        remote = reader_packet(row, 7, origin=b"https://nocturne.invalid:8443")
        before = bytes(self.frame)
        for packet in (frame[:-1], remote+b"!", reader_packet(row, 4097),
                       reader_packet(row, 7, page=2), reader_packet(row, 7, pages=2),
                       reader_packet(row, 7, origin=b"https://nocturne.invalid/edit"),
                       reader_packet(row, 7, origin=b"http://untrusted\nvesh> "),
                       reader_packet(row, 7, origin=b"https://"+b"x"*249)):
            self.assertEqual(self.present(1, packet), 0)
        for text in (b"", b"\0row\n", b"\7x\n", b"\1x\x1b\n", b"\1x\xff\n",
                     b"\1"+b"x"*85+b"\n", b"\1\n"*17, b"\1bad"):
            self.assertEqual(self.present(1, reader_packet(text, 10)), 0)
        for pos in (4, 5, 6, 8, 10, 12, 14, 22):
            mutated = bytearray(remote)
            mutated[pos] ^= 1
            self.assertEqual(self.present(1, bytes(mutated)), 0)
        self.assertEqual(self.present(2, frame), 0)
        self.assertEqual(self.present(8193, remote), 0)
        self.assertEqual(self.frame, before)
        self.assertEqual(self.present(1, frame), 2305)
        local = bytes(self.frame)
        self.assertEqual(self.present(2305, remote), 2305)
        self.assertNotEqual(local, self.frame)
        self.assertEqual(local[136*4096:], self.frame[136*4096:])
        largest = reader_packet((b"\6"+b"x"*84+b"\n")*16, 4096, pages=256,
                                origin=b"https://"+b"x"*248)
        self.assertEqual(self.present(2305, largest), 2305)
        for y in range(512):
            start = y*4096
            if 56 <= y < 456:
                self.assertEqual(self.frame[start:start+96], before[start:start+96])
                start += 792*4
            self.assertEqual(self.frame[start:(y+1)*4096], before[start:(y+1)*4096])

    def test_broker_grant(self):
        for access in range(3):
            self.assertEqual(self.engine.call("start", self.frame, self.art, 1, access), 1)
            without = bytes(self.frame)
            self.assertEqual(self.engine.call("start", self.frame, self.art, 1, access | 4), 1)
            self.assertNotEqual(without[:41*4096], self.frame[:41*4096])
            self.assertEqual(without[41*4096:], self.frame[41*4096:])
            self.assertEqual(self.frame[18*4096+644*4:18*4096+645*4], self.frame[17*4096+24*4:17*4096+25*4])

    def test_geometry(self):
        before = self.frame[:]
        for isa, mode in ((0, 0), (4, 0), (2, 3), (3, 7), (1, 8), (1, 2**64-1)):
            self.assertEqual(self.engine.call("start", self.frame, self.art, isa, mode), 0)
        for wrong in (self.art[:-1], self.art+b"\0"):
            self.assertEqual(self.engine.call("start", self.frame, wrong, 3, 2), 0)
        small = bytearray(4096)
        self.assertEqual(self.engine.call("start", small, self.art, 1, 2), 0)
        self.assertFalse(any(small))
        for pos in (0, 2401, 4096, 4097, 6497, 2**64-1):
            self.assertEqual(self.feed(pos, 65), 0)
        self.assertEqual(self.feed(1, 256), 0)
        self.assertEqual(self.frame, before)

    def test_wrap(self):
        for pos in (1, 96, 97, 2304, 2305, 2400):
            with self.subTest(pos=pos):
                full = pos % 96 == 0
                self.assertEqual(self.feed(pos, 65), pos+4096 if full else pos+1)
                self.assertEqual(self.feed(pos, 8), max(1, pos-1))
                self.assertEqual(self.feed(pos, 13), pos-(pos-1)%96)
                line = min(2305, ((pos-1)//96+1)*96+1)
                self.assertEqual(self.feed(pos, 10), line)
                if full:
                    self.assertEqual(self.feed(4096+pos, 10), line)
                    self.assertEqual(self.feed(4096+pos, 8), pos)
                    self.assertEqual(self.feed(4096+pos, 65), line+1)

    def test_glyphs_and_chrome(self):
        # The font generator emits 95 distinct eight-by-sixteen cells.
        cells = {self.art[48+64*i:112+64*i] for i in range(95)}
        self.assertEqual(len(cells), 95)
        self.assertIn(bytes(64), cells)
        self.assertEqual(self.art[:12].hex(), "11182100768b40d7dceaf0f6")
        before = self.frame[:]
        state = 1
        for value in range(32, 127):
            state = self.feed(state, value)
        self.assertEqual(state, 96)
        self.assertNotEqual(before, self.frame)
        # The scroll copies only the terminal area, leaving the side panel
        # and the header, shortcuts and display label byte-identical.
        self.assertEqual(self.feed(2400, 10), 2305)
        for row in range(512):
            start = row*4096
            if 56 <= row < 456:
                start += 792*4
            end = (row+1)*4096
            self.assertEqual(self.frame[start:end], before[start:end])

    def test_replay_identity(self):
        self.assertEqual(sha256(self.art).hexdigest(), "f12371aef4c35707892b5d13735a137310e3dd0c04c9fd7d94c90283f6802e99")
        frame = term.render("riscv64", 0, SPLASH.read_bytes())
        self.assertEqual(len(frame), 1024*512*3)
        self.assertEqual(frame[:3], b"\x11\x18\x21")
        for arch, mode in (("aarch64", 0), ("x86_64", 1), ("riscv64", 2)):
            self.assertNotEqual(term.render(arch, mode, SPLASH.read_bytes()), frame)


class Inspection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = term.inspector()
        cls.font = term.ART.read_bytes()

    def setUp(self):
        self.frame = bytearray(2 << 20)
        self.client = bytes(len(self.frame))

    def inspect(self, *, client=None, isa=1, font=None, access=0, snapshot=129 << 4 | 12):
        return self.engine.call("inspect", self.frame, self.client if client is None else client,
                                self.font if font is None else font, isa, access, snapshot)

    def test_provenance(self):
        self.assertEqual(self.inspect(), 1)
        empty = self.frame[:]
        self.assertEqual(self.inspect(client=b"\0\0\0\xff"*524288), 1)
        self.assertEqual(self.frame, empty)
        client = b"\x18\x40\xff\xff"*524288
        self.assertEqual(self.inspect(client=client), 1)
        for row in range(128, 384):
            offset = (row*1024+48)*4
            empty[offset:offset+2048] = b"\x0c\x20\x7c\x00"*512
        self.assertEqual(self.frame, empty)

    def test_grants(self):
        hashes = set()
        for access in (0, 1, 2, 4, 5, 6):
            for state in (4, 129 << 4 | 4, 129 << 4 | 12):
                self.assertEqual(self.inspect(access=access, snapshot=state), 1)
                hashes.add(sha256(self.frame).digest())
        self.assertEqual(len(hashes), 18)

    def test_bounds(self):
        for bad in (dict(isa=0), dict(isa=4), dict(access=3), dict(access=7), dict(access=8),
                    dict(snapshot=12), dict(snapshot=0), dict(snapshot=1 << 36 | 4),
                    dict(client=self.client[:-8]), dict(font=self.font[:-1])):
            self.assertEqual(self.inspect(**bad), 0)
        del self.frame[-8:]
        self.assertEqual(self.inspect(), 0)
        self.assertFalse(any(self.frame))


class Output(unittest.TestCase):
    def test_png(self):
        raw = bytes(range(256))*6144
        image = term.png(raw)
        self.assertEqual(image[:8], b"\x89PNG\r\n\x1a\n")
        offset = 8
        for expected in (b"IHDR", b"IDAT", b"IEND"):
            length, kind = struct.unpack_from(">I4s", image, offset)
            self.assertEqual(kind, expected)
            content = image[offset+8:offset+8+length]
            crc, = struct.unpack_from(">I", image, offset+8+length)
            self.assertEqual(crc, zlib.crc32(kind+content))
            if kind == b"IDAT":
                self.assertEqual(zlib.decompress(content), (b"\0"+raw[:3072])*512)
            offset += 12+length
        self.assertEqual(offset, len(image))
        self.assertRaises(ValueError, term.png, raw[:-1])

    def test_failed_session(self):
        capture = Path(self.enterContext(TemporaryDirectory()))/"frame.png"

        def render(commands):
            return term.scripted("aarch64", [], (), commands, capture, b"vesh> ", b"retired\n")

        with patch("display_session.capture", side_effect=ValueError("session ended")) as run:
            self.assertRaises(ValueError, render, b"exit\necho late")
            self.assertRaises(ValueError, render, b"\x04")
            self.assertRaises(ValueError, render, bytes(65537))
            run.assert_not_called()
            self.assertRaises(ValueError, render, b"prism sysinfo\nexit\n")
            self.assertFalse(capture.exists())
            self.assertEqual(run.call_args.args[2], [(b"", b"\nvesh> "), (b"prism sysinfo\n", b"\nvesh> ")])
            capture.write_bytes(b"preserved")
            self.assertRaises(FileExistsError, render, b"")
            self.assertEqual(capture.read_bytes(), b"preserved")
            self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

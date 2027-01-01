"""Exercise the actual native renderer and the script-to-PNG boundary."""
from hashlib import sha256
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

import local_library
from rv64 import SPLASH
import terminal_boot as term


class Renderer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = local_library.load("vesperglass/terminal", "monitor", term.EXPORTS)
        cls.art = term.ART.read_bytes()

    def setUp(self):
        self.frame = bytearray(2 << 20)
        self.assertEqual(self.engine.call("start", self.frame, self.art, 1, 0), 1)

    def feed(self, state, value):
        return self.engine.call("feed", self.frame, self.art, state, value)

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

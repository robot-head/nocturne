"""Check the byte stream, transport and DMA bounds against independent records."""
import struct
import unittest

from guest_keyboard import EXPORTS
from local_library import load


class Keyboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = load("drivers/keyboard", "keyboard", EXPORTS, ("drivers/transport",))

    def setUp(self):
        self.state = 0

    def key(self, code, value=1, kind=1):
        event = struct.pack("<HHI", kind, code, value)
        result = self.engine.call("stroke", self.state, int.from_bytes(event, "little"))
        self.state = result >> 8
        return bytes([result & 255]) if result & 255 else b""

    def test_layout(self):
        # Match the QEMU input key numbers, including both Enter keys.
        cases = [(2, b"1234567890-=", b"!@#$%^&*()_+"),
                 (16, b"qwertyuiop[]", b"QWERTYUIOP{}"),
                 (30, b"asdfghjkl;'\x60", b'ASDFGHJKL:"~'),
                 (43, b"\\zxcvbnm,./", b"|ZXCVBNM<>?")]
        for start, plain, upper in cases:
            for shifted, chars in ((False, plain), (True, upper)):
                if shifted:
                    self.assertEqual(self.key(42), b"")
                for code, expected in enumerate(chars, start):
                    with self.subTest(code=code, shifted=shifted):
                        self.assertEqual(self.key(code), bytes([expected]))
                        self.assertEqual(self.key(code, 2), bytes([expected]))
                        self.assertEqual(self.key(code, 0), b"")
                self.key(42, 0)
        self.assertEqual(b"".join(map(self.key, [57, 14, 15, 28, 96])), b" \b\t\r\r")

    def test_modifiers(self):
        self.key(42)
        self.key(54)
        self.key(42, 0)
        self.assertEqual(self.key(30), b"A")
        self.key(58)
        self.key(58)
        self.key(58, 2)
        self.key(58, 0)
        self.assertEqual(self.key(30), b"a")
        self.assertEqual(self.key(2), b"!")
        self.key(54, 0)
        self.assertEqual(self.key(2), b"1")
        self.assertEqual(self.key(30), b"A")
        self.key(58)
        self.key(58, 0)
        self.assertEqual(self.state, 0)
        for side in (29, 97):
            self.key(side)
            self.assertEqual(self.key(46), b"\x03")
            self.assertEqual(self.key(32), b"\x04")
            self.assertEqual(self.key(47), b"")
            self.key(side, 0)
        for modifier in (56, 100, 125, 126):
            self.key(modifier)
            self.assertEqual(self.key(28), b"")
            self.key(modifier, 0)
        self.assertEqual(self.state, 0)

    def test_editor(self):
        for code, value in ((102, 1), (103, 16), (105, 2), (106, 6), (107, 5), (108, 14), (111, 24)):
            self.assertEqual(self.key(code), bytes([value]))
            self.assertEqual(self.key(code, 0), b"")
        for side in (29, 97):
            self.key(side)
            for code, letter in zip((30, 48, 46, 32, 18, 33, 38, 49, 24, 25, 45, 21, 44),
                                    b"abcdeflnopxyz", strict=True):
                self.assertEqual(self.key(code), bytes([letter & 31]))
            self.key(side, 0)

    def test_attention(self):
        self.key(42)
        self.assertEqual(self.key(88, 2), b"")
        self.assertEqual(self.key(88, kind=2), b"")
        self.assertEqual(self.state, 1)
        self.assertEqual(self.key(88), b"")
        for kind, code, value in [(1, 88, 1), (1, 88, 2), (0, 3, 0), (1, 88, 1),
                                  (0, 0, 0), (1, 88, 1), (1, 88, 0), (1, 88, 2)]:
            self.assertEqual(self.key(code, value, kind), b"")
            self.assertTrue(self.state & 2048)
        for code in range(256):
            if code != 88:
                for value in (1, 2, 0):
                    self.assertEqual(self.key(code, value), b"")
                    self.assertTrue(self.state & 2048)
        self.assertEqual(self.key(88), b"")
        self.assertEqual(self.key(88, 0), b"")
        self.assertFalse(self.state & 2048)
        self.assertEqual(self.key(30, 2), b"")
        self.assertEqual(self.key(30), b"a")
        self.assertEqual(self.state, 0)

    def test_discontinuity(self):
        self.key(42)
        self.assertEqual(self.key(30, 3), b"")
        self.assertEqual(self.key(30, kind=2), b"")
        self.assertEqual(self.key(65535), b"")
        self.assertEqual(self.key(3, 0, 0), b"")
        self.assertEqual(self.key(30), b"")
        self.assertEqual(self.key(0, 0, 0), b"")
        self.assertEqual(self.key(30), b"a")

    def test_page(self):
        for base in (4096, 0x81000000, 0xfffff000):
            actual = bytearray(b"x"*4096)
            self.assertEqual(self.engine.call("prepare", actual, base), 1)
            expected = bytearray(4096)
            struct.pack_into("<HH", expected, 1024, 1, 64)
            for slot in range(64):
                struct.pack_into("<QIHH", expected, slot*16, base+2048+8*slot, 8, 2, 0)
                struct.pack_into("<H", expected, 1028+slot*2, slot)
            self.assertEqual(actual, expected)
        for length, base in ((4095, 4096), (4097, 4096), (4096, 0), (4096, 4097),
                             (4096, 2**32), (4096, 2**64-4096)):
            actual = bytearray(b"x"*length)
            self.assertEqual(self.engine.call("prepare", actual, base), 0)
            self.assertEqual(actual, b"x"*length)

    def test_recycle(self):
        for head in (0, 1, 63, 64, 65500, 65535):
            for delta in (0, 1, 63, 64, 65, 65535):
                tail = (head+delta) % 65536
                for index, length in ((head % 64, 8), ((head+1) % 64, 8),
                                      (64, 8), (head % 64, 7), (head % 64, 9)):
                    expected = 0 < delta <= 64 and index == head % 64 and length == 8
                    answer = self.engine.call("completion", head, tail, index, length)
                    self.assertEqual(answer, int(expected))
        for head, tail in ((65536, 1), (0, 65537)):
            self.assertEqual(self.engine.call("completion", head, tail, 0, 8), 0)

    def test_pci(self):
        fields = [0]*64
        fields[0], fields[1], fields[2] = 0x10521af4, 0x100000, 0x09000001
        fields[8], fields[13] = 12, 0x70
        fields[16:20] = [0x01100009, 4, 0, 4096]
        fields[20:24] = [0x03104009, 4, 4096, 4096]
        fields[24:28] = [0x04105009, 4, 8192, 4096]
        fields[28:33] = [0x02146009, 4, 12288, 4096, 4]

        def bind():
            return self.engine.call("bind", struct.pack("<64Q", *fields))

        self.assertEqual(bind(), 0xe0020000)
        for slot, value in ((0, 0x10411af4), (2, 0x02000001), (8, 0), (13, 255),
                            (28, 0x02147009), (29, 2), (30, 8192), (32, 0)):
            saved, fields[slot] = fields[slot], value
            self.assertEqual(bind(), 0)
            fields[slot] = saved
        self.assertEqual(self.engine.call("pci", 8, 0), 8 << 32 | 18)
        self.assertEqual(self.engine.call("pci", 8, 1), 0)
        self.assertEqual(self.engine.call("pci", 0, 2), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

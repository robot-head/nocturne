"""Check the unprivileged Vesper handler with raw integer register banks."""
from pathlib import Path
from struct import pack, pack_into, unpack_from
from tempfile import TemporaryDirectory
import unittest

from aegis_elf import SIGNATURE
from native import Library

DATA = 0x520000
STACK = 0x5a0000
ALL = (1 << 64)-1


class Handler(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = Path(cls.enterClassContext(TemporaryDirectory()))
        src = Path(__file__).resolve().parents[1]/"aegis/sentry"
        cls.sentry = Library(src, work, "sentry", SIGNATURE)

    def setUp(self):
        self.state = bytearray(128*8)
        pack_into("<4Q", self.state, 0, 3, 99, 22, 40)
        pack_into("<3Q", self.state, 80, DATA, DATA, DATA+256)
        self.data = bytearray(256)
        self.stack = bytearray(256)
        self.out = bytearray(65536)
        self.stdin = b"abcdef"

    def get(self, index):
        return unpack_from("<Q", self.state, 8*index)[0]

    def syscall(self, nr, a=0, b=0, c=0, d=0, e=0, f=0):
        frame = [0]*32
        for i, value in zip((10, 17, 1, 12, 6, 4, 5), (nr, a, b, c, d, e, f)):
            frame[i] = value & ALL
        n = self.sentry.call("dispatch", self.state, pack("<32Q", *frame), b"code", b"text",
                             self.stdin, self.data, self.stack, self.out)
        return n if n <= ALL//2 else n-ALL-1

    def test_vector(self):
        # Overwriting the second descriptor during the first read must
        # not affect its destination.
        pack_into("<4Q", self.data, 0, DATA+16, 3, STACK+4, 6)
        self.assertEqual(self.syscall(19, 0, DATA, 2), 6)
        self.assertEqual(self.data[16:19], b"abc")
        self.assertEqual(self.stack[4:7], b"def")
        pack_into("<8Q", self.data, 0, 0x400000, 4, 0x500000, 4, STACK+4, 3, 0, 0)
        self.assertEqual(self.syscall(20, 2, DATA, 4), 11)
        self.assertEqual(self.out[32768:32779], b"codetextdef")
        self.assertEqual((self.get(6), self.get(7)), (0, 11))

    def test_descriptor(self):
        self.assertEqual(self.syscall(20, 1, -4, 1), -14)
        self.assertEqual(self.syscall(20, 1, DATA, 65), -22)
        self.assertEqual(self.syscall(20, 1, -1, 0), 0)
        self.assertEqual(self.syscall(19, 1, DATA, 1), -9)
        pack_into("<4Q", self.stack, 0, 0x500000, 4, DATA+255, 2)
        self.assertEqual(self.syscall(20, 1, STACK, 2), 4)
        self.assertEqual(self.out[:4], b"text")
        self.assertEqual(self.syscall(3, 1), 0)
        self.assertEqual(self.syscall(20, 1, STACK, 2), -9)
        self.assertEqual(self.syscall(3, 1), -9)
        self.assertEqual(self.syscall(1, 1 << 32 | 2, 0x400000, 2), -9)
        self.assertEqual(self.syscall(1, -1, DATA, 1), -9)

    def test_input(self):
        self.assertEqual(self.syscall(0, 0, DATA-1, 4), -14)
        self.assertEqual(self.syscall(0, 0, 0x400000, 4), -14)
        self.assertEqual(self.syscall(0, 0, STACK+254, 3), -14)
        self.assertEqual(self.get(8), 0)
        self.assertEqual(self.syscall(0, 0, STACK+254, 2), 2)
        self.assertEqual(self.stack[-2:], b"ab")
        self.assertEqual(self.syscall(0, 0, DATA, 8), 4)
        self.assertEqual(self.syscall(0, 0, DATA, 1), 0)
        self.assertEqual(self.data[:4], b"cdef")

    def test_tls(self):
        self.assertEqual(self.syscall(158, 0x1002, STACK+128), 0)
        self.assertEqual(self.get(14), STACK+129)
        for invalid in (42, 0x600000, 1 << 63, -1):
            self.assertEqual(self.syscall(158, 0x1002, invalid), -13)
            self.assertEqual(self.get(14), STACK+129)
        self.assertEqual(self.syscall(158, 0x1001, STACK), -22)

    def grant(self):
        path = b"/dir/file"
        packet = pack("<I", 5)+b"/dir/"+pack("<5I", len(path), 5, 0o100640, 99, 22)+path+b"12345"
        self.stdin += packet
        pack_into("<Q", self.state, 15*8, len(packet))
        self.data[:len(path)+1] = path+b"\0"

    def test_grant(self):
        self.assertEqual(self.syscall(257, -100, DATA, 0), -13)
        self.grant()
        self.assertEqual(self.syscall(0, 0, STACK, 255), 6)
        self.assertEqual(self.stack[:7], b"abcdef\0")
        self.assertEqual(self.syscall(257, -100, DATA, 1), -13)
        self.assertEqual(self.syscall(257, 0, DATA+5, 0), -9)
        self.assertEqual(self.syscall(257, -100, DATA+2, 0), -2)
        self.assertEqual(self.syscall(257, -100, DATA, 0x80000), 3)
        self.assertEqual(self.syscall(2, DATA+5, 0), 4)
        self.assertEqual(self.syscall(0, 3, STACK, 2), 2)
        self.assertEqual(self.syscall(17, 3, STACK+2, 2, 3), 2)
        self.assertEqual(self.syscall(0, 3, STACK+4, 3), 3)
        self.assertEqual(self.stack[:7], b"1245345")
        self.assertEqual(self.syscall(0, 3, STACK, 1), 0)
        self.assertEqual(self.syscall(8, 4, -2, 2), 3)
        self.assertEqual(self.syscall(8, 4, -4, 1), -22)
        self.assertEqual(self.syscall(8, 4, 0, 1), 3)
        self.assertEqual(self.syscall(1, 4, DATA, 2), -9)
        self.assertEqual(self.syscall(5, 4, STACK+112), 0)
        self.assertEqual(unpack_from("<3I", self.stack, 112+24), (0o100640, 99, 22))
        self.assertEqual(unpack_from("<Q", self.stack, 112+48), (5,))
        self.assertEqual(self.syscall(5, 4, STACK+113), -14)
        self.assertEqual(self.syscall(3, 4), 0)
        self.assertEqual(self.syscall(0, 4, STACK, 1), -9)
        self.assertEqual(self.syscall(2, DATA, 0), 4)
        self.assertEqual(self.syscall(8, 4, 0, 1), 0)

    def test_capacity(self):
        self.grant()
        for slot in range(3, 19):
            self.assertEqual(self.syscall(2, DATA, 0), slot)
        self.assertEqual(self.syscall(2, DATA, 0), -24)
        self.assertEqual(self.syscall(2, ALL, 0), -14)
        self.assertEqual(self.syscall(3, 18), 0)
        self.assertEqual(self.syscall(2, DATA, 0), 18)

    def test_lifetime(self):
        self.assertEqual(self.syscall(12, 0), DATA)
        self.assertEqual(self.syscall(12, DATA+96), DATA+96)
        self.assertEqual(self.syscall(12, DATA+512), DATA+96)
        self.assertEqual(self.syscall(60, 13), 0)
        self.assertEqual(self.syscall(102), -22)
        self.assertEqual((self.get(4), self.get(5)), (4, 14))
        pack_into("<Q", self.state, 5*8, 0)
        pack_into("<Q", self.state, 3*8, 4)
        self.assertEqual(self.syscall(102), -22)
        self.assertEqual(self.get(4), 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)

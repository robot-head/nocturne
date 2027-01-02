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
        self.state = bytearray(256*8)
        pack_into("<4Q", self.state, 0, 3, 99, 22, 40)
        pack_into("<3Q", self.state, 80, DATA, DATA, DATA+256)
        self.data = bytearray(256)
        self.stack = bytearray(256)
        self.out = bytearray(65536+4*8192)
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

    def pipe(self, flags=0x80800):
        self.assertEqual(self.syscall(293, STACK, flags), 0)
        return unpack_from("<2I", self.stack)

    def test_pipe(self):
        self.assertEqual(self.syscall(293, STACK, 1), -22)
        self.assertEqual(self.syscall(293, DATA+249, 0), -14)
        r, w = self.pipe()
        self.assertEqual((r, w), (3, 4))
        self.assertEqual(self.syscall(0, r, STACK, 2), -11)
        self.assertEqual(self.syscall(0, w, STACK, 2), -9)
        self.assertEqual(self.syscall(1, r, STACK, 2), -9)
        self.assertEqual(self.syscall(5, r, STACK), 0)
        self.assertEqual(unpack_from("<I", self.stack, 24)[0], 0o10600)
        self.assertEqual(self.syscall(8, r, 0, 0), -29)
        self.assertEqual(self.syscall(17, r, STACK, 1), -29)
        self.assertEqual(self.syscall(1, w, DATA+255, 2), -14)
        pack_into("<4Q", self.data, 0, 0x400000, 4, 0x500000, 4)
        self.assertEqual(self.syscall(20, w, DATA, 2), 8)
        self.assertEqual(self.syscall(3, w), 0)
        self.assertEqual(self.pipe(), (4, 5))
        self.assertEqual(self.syscall(0, 4, DATA, 1), -11)
        self.assertEqual(self.syscall(0, r, STACK+255, 2), -14)
        pack_into("<4Q", self.data, 0, DATA+48, 3, STACK, 6)
        self.assertEqual(self.syscall(19, r, DATA, 2), 8)
        self.assertEqual(self.data[48:51]+self.stack[:5], b"codetext")
        self.assertEqual(self.syscall(0, r, DATA, 1), 0)
        self.assertEqual(self.syscall(3, 4), 0)
        self.assertEqual(self.syscall(1, 5, DATA, 1), -32)
        self.assertEqual(self.out[:65536], bytes(65536))

    def test_pipe_wrap(self):
        r, w = self.pipe()
        self.data = bytearray(range(256))*40
        self.stack = bytearray(8192)
        self.assertEqual(self.syscall(1, w, DATA, 8190), 8190)
        self.assertEqual(self.syscall(1, w, DATA, 3), -11)
        pack_into("<4Q", self.stack, 0, DATA, 2, DATA, 1)
        self.assertEqual(self.syscall(20, w, STACK, 2), -11)
        self.assertEqual(self.syscall(0, r, STACK, 8160), 8160)
        self.assertEqual(self.stack[:8160], self.data[:8160])
        self.assertEqual(self.syscall(1, w, DATA+7, 9000), 8162)
        self.assertEqual(self.syscall(1, w, DATA, 1), -11)
        self.assertEqual(self.syscall(0, r, STACK, 9000), 8192)
        self.assertEqual(self.stack, self.data[8160:8190]+self.data[7:8169])

    def test_pipe_capacity(self):
        self.arena(4096)
        self.assertEqual(self.syscall(22, DATA, -1), 0)
        self.assertEqual(self.syscall(9, 0, 4096, 1, 2, 3, 0), -9)
        self.assertEqual(self.syscall(1, 4, 0x400000, 4), 4)
        for n in (5, 7, 9):
            self.assertEqual(self.pipe(), (n, n+1))
        self.assertEqual(self.syscall(293, STACK), -24)
        self.assertEqual(self.syscall(3, 3), 0)
        self.assertEqual(self.syscall(293, STACK), -24)
        self.assertEqual(self.syscall(3, 4), 0)
        self.assertEqual(self.pipe(), (3, 4))
        self.assertEqual(self.syscall(0, 3, DATA, 4), -11)
        self.grant()
        for n in range(11, 18):
            self.assertEqual(self.syscall(2, DATA), n)
        self.assertEqual(self.syscall(293, STACK), -24)
        self.assertEqual(self.syscall(2, DATA), 18)

    def test_poll(self):
        r, w = self.pipe()
        pack_into("<ihhihhihhihh", self.data, 0, r, 1, 7, w, 4, 7, -1, 1, 7, 11, 1, 7)
        self.assertEqual(self.syscall(7, DATA, 4, 300), 2)
        self.assertEqual(unpack_from("<ihhihhihhihh", self.data),
                         (r, 1, 0, w, 4, 4, -1, 1, 0, 11, 1, 32))
        self.assertEqual(self.syscall(7, DATA, 1, -1), -11)
        self.assertEqual(self.syscall(7, DATA+225, 4), -14)
        self.assertEqual(self.syscall(7, DATA, 65), -22)
        self.assertEqual(self.syscall(271, DATA, 1, STACK, DATA+128), -38)
        pack_into("<QQ", self.stack, 0, 1, 1)
        self.assertEqual(self.syscall(271, DATA, 1, STACK), 0)
        self.assertEqual(self.get(22), 1000007001)
        self.assertEqual(unpack_from("<2Q", self.stack), (0, 0))
        self.assertEqual(self.syscall(1, w, 0x400000, 4), 4)
        self.assertEqual(self.syscall(3, w), 0)
        self.assertEqual(self.syscall(7, DATA, 1, -1), 1)
        self.assertEqual(unpack_from("<ihh", self.data), (r, 1, 17))
        self.assertEqual(self.syscall(7, 0, 0, 0), 0)

    def test_time(self):
        self.assertEqual(self.syscall(228, 1, DATA), 0)
        self.assertEqual(unpack_from("<2Q", self.data), (0, 1000))
        self.assertEqual(self.syscall(229, 0, STACK), 0)
        self.assertEqual(unpack_from("<2Q", self.stack), (0, 1))
        self.assertEqual(self.syscall(228, -3, DATA), -22)
        self.assertEqual(self.syscall(228, 1, DATA+241), -14)
        pack_into("<2q", self.data, 0, -1, 0)
        self.assertEqual(self.syscall(35, DATA), -22)
        pack_into("<2q", self.data, 0, 1, 1000000000)
        self.assertEqual(self.syscall(35, DATA), -22)
        pack_into("<2q", self.data, 0, 1, 999999999)
        self.assertEqual(self.syscall(35, DATA), 0)
        self.assertEqual(self.syscall(228, 0, STACK), 0)
        self.assertEqual(unpack_from("<2Q", self.stack), (2, 7999))
        pack_into("<2q", self.data, 0, 4, 123)
        self.assertEqual(self.syscall(230, 1, 1, DATA), 0)
        self.assertEqual(self.get(22), 4000000123)
        self.assertEqual(self.syscall(230, 1, 1, DATA), 0)
        self.assertEqual(self.get(22), 4000001123)
        self.assertEqual(self.syscall(96, STACK), 0)
        self.assertEqual(unpack_from("<2Q", self.stack), (4, 2))
        ep = self.syscall(291)
        self.assertEqual(self.syscall(232, ep, DATA, 1, 20), 0)
        self.assertEqual(self.get(22), 4020004123)
        self.assertEqual(self.syscall(232, ep, DATA, 1, -1), -11)

    def test_futex(self):
        pack_into("<I", self.data, 0, 42)
        pack_into("<QQ", self.stack, 0, 1, 0)
        self.assertEqual(self.syscall(202, DATA, 128, 43, STACK), -11)
        self.assertEqual(self.syscall(202, DATA, 128, 42), -11)
        self.assertEqual(self.syscall(202, DATA, 129, 1), 0)
        self.assertEqual(self.syscall(202, DATA, 0, 42, STACK), -110)
        self.assertEqual(self.get(22), 1000004000)
        self.assertEqual(self.syscall(202, DATA, 9, 42, STACK, 0, 1), -110)
        self.assertEqual(self.get(22), 1000005000)
        self.assertEqual(self.syscall(202, DATA, 9, 42, STACK, 0, 0), -22)
        self.assertEqual(self.syscall(202, DATA, 10, 4, 0, 0, 1), 0)
        self.assertEqual(self.syscall(202, DATA, 0x100, 4), -38)
        self.assertEqual(self.syscall(202, DATA+1, 0), -22)
        self.assertEqual(self.syscall(202, DATA, 0, 42, STACK+241), -14)
        self.assertEqual(self.syscall(202, self.arena(4096), 0), -14)

    def test_epoll(self):
        r, w = self.pipe()
        self.assertEqual(self.syscall(291, 0x100), -22)
        self.assertEqual(self.syscall(213, 0), -22)
        ep = self.syscall(291, 0x80000)
        self.assertEqual(ep, 5)
        self.assertEqual(self.syscall(233, ep, 1, 1, DATA), -1)
        self.assertEqual(self.syscall(233, ep, 1, ep, DATA), -22)
        self.assertEqual(self.syscall(233, ep, 1, 6, DATA), -9)
        self.assertEqual(self.syscall(233, ep, 1, r, DATA+245), -14)
        key = 0x8000000012345678
        pack_into("<IQ", self.data, 0, 0x40000001, key)
        self.assertEqual(self.syscall(233, ep, 1, r, DATA), 0)
        self.assertEqual(self.syscall(233, ep, 1, r, DATA), -17)
        self.assertEqual(self.syscall(232, ep, STACK, 1), 0)
        self.assertEqual(self.syscall(232, ep, STACK, 0), -22)
        self.assertEqual(self.syscall(281, ep, STACK, 1, 0, DATA), -38)
        self.assertEqual(self.syscall(1, w, 0x400000, 4), 4)
        self.assertEqual(self.syscall(232, ep, STACK+245, 1), -14)
        self.assertEqual(self.syscall(232, ep, STACK, 1), 1)
        self.assertEqual(unpack_from("<IQ", self.stack), (1, key))
        self.assertEqual(self.syscall(232, ep, STACK, 1), 0)
        self.assertEqual(self.syscall(233, ep, 3, r, DATA), 0)
        self.assertEqual(self.syscall(3, w), 0)
        self.assertEqual(self.syscall(281, ep, STACK, 1), 1)
        self.assertEqual(unpack_from("<IQ", self.stack), (17, key))
        self.assertEqual(self.syscall(233, ep, 2, r, -1), 0)
        self.assertEqual(self.syscall(233, ep, 2, r, -1), -2)
        self.assertEqual(self.syscall(232, ep, STACK, 1), 0)

    def test_epoll_reuse(self):
        ep = self.syscall(213, 1)
        r, w = self.pipe()
        _, other = self.pipe()
        for fd in (w, other):
            pack_into("<IQ", self.data, 0, 4, fd)
            self.assertEqual(self.syscall(233, ep, 1, fd, DATA), 0)
        for fd in (w, other, w):
            self.assertEqual(self.syscall(232, ep, STACK, 1), 1)
            self.assertEqual(unpack_from("<IQ", self.stack), (4, fd))
        self.assertEqual(self.syscall(3, r), 0)
        self.assertEqual(self.syscall(232, ep, STACK, 2), 2)
        self.assertEqual(unpack_from("<IQIQ", self.stack), (4, other, 12, w))
        self.assertEqual(self.syscall(3, w), 0)
        self.assertEqual(self.pipe(), (r, w))
        self.assertEqual(self.syscall(232, ep, STACK, 2), 1)
        self.assertEqual(unpack_from("<IQ", self.stack), (4, other))
        self.assertEqual(self.syscall(3, ep), 0)
        self.assertEqual(self.syscall(291, 0), ep)
        self.assertEqual(self.syscall(232, ep, STACK, 2), 0)

    def arena(self, page):
        self.data = bytearray(0x60000)
        pack_into("<Q", self.state, 16*8, page)
        return 0x540000

    def test_pages(self):
        a = self.arena(4096)
        self.assertEqual(self.syscall(0, 0, a, 2), -14)
        self.assertEqual(self.syscall(9, 0, 4097, 3, 0x22, -1), a)
        self.assertEqual((self.get(17), self.get(18), self.get(19)), (3, 3, 3))
        self.assertEqual((self.get(20), self.get(21)), (a | 3, 2))
        self.assertEqual(self.syscall(0, 0, a+4094, 4), 4)
        self.assertEqual(self.syscall(10, a+4096, 4096, 1), 0)
        self.assertEqual(self.syscall(0, 0, a+4095, 2), -14)
        self.assertEqual(self.syscall(1, 1, a+4094, 4), 4)
        self.assertEqual(self.out[:4], b"abcd")
        self.assertEqual(self.syscall(10, a, 4096, 7), -13)
        self.assertEqual(self.syscall(10, a, 4096, 0), 0)
        self.assertEqual(self.syscall(1, 1, a, 1), -14)
        self.assertEqual(self.syscall(20, 1, a, 1), -14)
        self.assertEqual(self.syscall(11, a, 8192), 0)
        self.assertEqual(self.syscall(10, a+4096, 4096, 3), -12)
        self.assertEqual(self.syscall(1, 1, a+4096, 2), -14)
        self.assertEqual(self.syscall(9, 0, 8192, 1, 0x22, -1), a)
        self.assertEqual(self.data[0x20000:0x22000], bytes(8192))

    def test_map_file(self):
        a = self.arena(16384)
        self.grant()
        self.assertEqual(self.syscall(2, DATA, 0), 3)
        self.assertEqual(self.syscall(9, a+4096, 12, 1, 0x12, 3), -22)
        self.assertEqual(self.syscall(9, 0, 12, 1, 2, 3, 8), -22)
        self.assertEqual(self.syscall(9, a, 12, 1, 0x100002, 3), a)
        self.assertEqual(self.syscall(9, a, 12, 1, 0x100002, 3), -17)
        self.assertEqual(self.syscall(9, 0, 4096, 3, 0x22, -1), a+16384)
        self.assertEqual(self.syscall(3, 3), 0)
        self.assertEqual(self.data[0x20000:0x20008], b"12345\0\0\0")
        self.assertEqual(self.syscall(11, a, 4096), 0)
        self.assertEqual(self.syscall(1, 1, a+4095, 1), -14)

    def test_map_limit(self):
        a = self.arena(4096)
        self.assertEqual(self.syscall(9, DATA, 4096, 3, 0x32, -1), -22)
        self.assertEqual(self.syscall(9, a, 0, 3, 0x22, -1), -22)
        self.assertEqual(self.syscall(9, a, -1, 3, 0x22, -1), -12)
        self.assertEqual(self.syscall(9, a, 0x40000, 3, 0x22, -1), a)
        self.assertEqual(self.get(17), ALL)
        self.assertEqual(self.syscall(9, 0, 4096, 3, 0x22, -1), -12)
        self.assertEqual(self.syscall(11, 0x57f000, 4096), 0)
        self.assertEqual(self.syscall(9, 0, 4096, 3, 0x22, -1), 0x57f000)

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

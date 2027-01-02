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
        self.state = bytearray(304*8)
        pack_into("<4Q", self.state, 0, 3, 99, 22, 40)
        pack_into("<3Q", self.state, 80, DATA, DATA, DATA+256)
        self.data = bytearray(256)
        self.stack = bytearray(256)
        self.out = bytearray(65536+4*8192)
        self.stdin = b"abcdef"
        self.code, self.ro = b"code", b"text"

    def get(self, index):
        return unpack_from("<Q", self.state, 8*index)[0]

    def syscall(self, nr, a=0, b=0, c=0, d=0, e=0, f=0):
        frame = [0]*32
        for i, value in zip((10, 17, 1, 12, 6, 4, 5), (nr, a, b, c, d, e, f)):
            frame[i] = value & ALL
        n = self.sentry.call("dispatch", self.state, pack("<32Q", *frame), self.code, self.ro,
                             self.stdin, self.data, self.stack, self.out)
        return n if n <= ALL//2 else n-ALL-1

    def test_relro(self):
        self.state.extend(bytes(32))
        self.code, self.ro = bytes(0xa0000), b""
        self.data = bytearray(0xe0000)
        for slot, value in ((13, 0x400000), (16, 4096), (31, 0x4a0000)):
            pack_into("<Q", self.state, slot*8, value)
        pack_into("<3Q", self.state, 304*8, 0x511000, 0x4a1000, 0x513000)
        for addr in (0x4fffff, 0x500000, 0x503000, 0x510fff):
            self.assertEqual(self.syscall(0, 0, addr, 2), -14)
        self.assertEqual(self.syscall(1, 1, 0x503000, 2), 2)
        self.assertEqual(self.syscall(0, 0, 0x4a0000, 1), 1)
        self.assertEqual(self.syscall(0, 0, 0x511000, 1), 1)
        for addr, size, prot in ((0x511000, 4096, 1), (0x511000, 8192, 3), (0x4a0000, 8192, 1),
                                 (0x4a1000, 4096, 1), (0x503000, 4096, 1)):
            self.assertLess(self.syscall(10, addr, size, prot), 0)
            self.assertEqual(self.get(307), 0)
        self.assertEqual(self.syscall(10, 0x4a0000, 4096, 1), 0)
        self.assertEqual((self.get(20), self.get(21), self.get(307)), (0x4a0001, 1, 1))
        self.assertEqual(self.syscall(0, 0, 0x4a0000, 1), -14)
        self.assertEqual(self.syscall(0, 0, 0x4a1000, 1), 1)
        self.assertEqual(self.syscall(10, 0x511000, 8192, 1), 0)
        self.assertEqual((self.get(20), self.get(21), self.get(307)), (0x511001, 2, 3))
        self.assertEqual(self.syscall(0, 0, 0x512fff, 2), -14)
        self.assertEqual(self.syscall(0, 0, 0x513000, 1), 1)
        self.assertLess(self.syscall(10, 0x511000, 8192, 3), 0)
        self.assertEqual(self.get(307), 3)
        self.assertEqual(self.syscall(1, 1, 0x511000, 1), 1)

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

    def test_identity(self):
        self.stack = bytearray(b"?"*400)
        self.assertEqual(self.syscall(63, STACK+11), -14)
        self.assertEqual(self.stack, b"?"*400)
        self.assertEqual(self.syscall(63, STACK+10), 0)
        fields = [b"Linux", b"nocturne", b"0.1.0-aegis", b"Nocturne", b"x86_64", b"(none)"]
        self.assertEqual(self.stack[10:], b"".join(v.ljust(65, b"\0") for v in fields))
        for ident, change, getter in [(99, 105, 118), (22, 106, 120)]:
            self.assertEqual(self.syscall(change, 0), -1)
            self.assertEqual(self.syscall(change, ident), 0)
            self.assertEqual(self.syscall(getter, DATA, DATA+4, DATA+8), 0)
            self.assertEqual(unpack_from("<3I", self.data), (ident,)*3)
            self.assertEqual(self.syscall(getter, DATA, 0x400000, DATA+4), -14)
        self.assertEqual(self.syscall(79, DATA, 1), -34)
        self.assertEqual(self.syscall(79, DATA, 2), 2)
        self.assertEqual(self.data[:2], b"/\0")
        self.grant()
        self.assertEqual(self.syscall(79, DATA, 4), -34)
        self.assertEqual(self.syscall(79, STACK, 5), 5)
        self.assertEqual(self.stack[:5], b"/dir\0")
        self.assertEqual(self.syscall(79, 0x400000, 5), -14)
        self.assertEqual(self.syscall(79, STACK+396, 5), -14)

    def test_fcntl(self):
        for fd, flags in [(0, 0), (1, 1), (2, 1)]:
            self.assertEqual(self.syscall(72, fd, 3), flags)
        self.assertEqual(self.syscall(72, 3, 1), -9)
        self.assertEqual(self.syscall(72, 0, 4, 0x400), -22)
        self.assertEqual(self.syscall(72, 2, 2, 1), 0)
        self.assertEqual(self.syscall(72, 2, 1), 1)
        self.assertEqual(self.syscall(72, 2, 3), 1)
        r, w = self.pipe()
        self.assertEqual(self.syscall(72, r, 3), 0x800)
        self.assertEqual(self.syscall(72, w, 3), 0x801)
        self.assertEqual(self.syscall(72, w, 4, 1), 0)
        self.assertEqual(self.syscall(72, w, 3), 1)
        self.assertEqual(self.syscall(72, w, 1), 1)
        self.assertEqual(self.syscall(3, r), 0)
        self.assertEqual(self.syscall(72, r, 3), -9)
        self.assertEqual(self.syscall(291, 0), r)
        self.assertEqual(self.syscall(72, r, 1), 0)
        self.assertEqual(self.syscall(72, r, 3), 2)
        self.grant()
        f = self.syscall(257, -100, DATA, 0x80800)
        self.assertEqual(self.syscall(72, f, 1), 1)
        self.assertEqual(self.syscall(72, f, 3), 0x800)
        self.assertEqual(self.syscall(1, f, DATA, 1), -9)

    def test_signal_masks(self):
        pack_into("<Q", self.data, 0, 0x40180)
        self.assertEqual(self.syscall(14, 0, DATA, STACK, 16), -22)
        self.assertEqual(self.syscall(14, 0, DATA, STACK, 8), 0)
        self.assertEqual(unpack_from("<Q", self.stack)[0], 0)
        self.assertEqual(self.syscall(14, 3, DATA, STACK, 8), -22)
        self.assertEqual(self.syscall(14, 0, DATA+249, 0, 8), -14)
        self.assertEqual(self.syscall(14, 1, DATA, 0x500000, 8), -14)
        self.assertEqual(self.syscall(56, 0x10f00, STACK+240), 2)
        self.assertEqual(self.syscall(14, 1, DATA, DATA, 8), 0)
        self.assertEqual(unpack_from("<Q", self.data)[0], 0x80)
        self.assertEqual(self.syscall(14, 0, 0, STACK, 8), 0)
        self.assertEqual(unpack_from("<Q", self.stack)[0], 0x80)
        self.assertEqual(self.syscall(14, 0, 0, STACK, 8), 0)
        self.assertEqual(unpack_from("<Q", self.stack)[0], 0)

    def test_clone3(self):
        args = [0x1390f00, 0, DATA+96, DATA+100, 0, STACK, 240, DATA+128, 0, 0, 0]
        pack_into("<11Q", self.data, 0, *args)
        for i, bad, err in [(0, 17, -22), (0, args[0] | 0x400000, -22),
                            (1, DATA, -22), (4, 17, -22), (5, 0, -22), (5, 0x500000, -14),
                            (5, DATA+96, -14), (6, ALL, -22), (7, 42, -22), (8, 1, -22),
                            (9, 1, -22), (10, 1, -22)]:
            pack_into("<Q", self.data, 8*i, bad)
            self.assertEqual(self.syscall(435, DATA, 88), err)
            pack_into("<Q", self.data, 8*i, args[i])
        self.assertEqual(self.syscall(435, DATA, 56), -22)
        self.assertEqual(self.syscall(435, DATA, 89), -7)
        self.assertEqual(self.syscall(435, ALL, 64), -14)
        self.assertEqual(self.data[96:104], bytes(8))
        self.assertEqual(self.syscall(435, DATA, 64), 2)
        self.transition(10, 2, 0)
        self.assertEqual(unpack_from("<II", self.data, 96), (2, 2))
        self.assertEqual(self.get(258), (1 << 48) | ((DATA+129) << 24) | (STACK+240))
        self.assertEqual(self.syscall(60, 0), 0)
        self.assertEqual(unpack_from("<II", self.data, 96), (0, 2))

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

    def transition(self, command, selected, result, phase=0):
        self.assertEqual((self.get(257), self.get(262), self.get(259), self.get(263)),
                         (command, selected, result & ALL, phase))

    def test_clone(self):
        self.arena(4096)
        args = (0x1390f00, STACK+240, DATA, DATA+4, DATA+96)
        for flags in [0, 17, args[0] | 17, args[0] | 0x1000, args[0] | 0x10000000]:
            self.assertEqual(self.syscall(56, flags, *args[1:]), -22)
        for i, invalid, error in [(1, STACK+241, -22), (1, 0x540010, -14), (2, ALL, -14),
                                  (3, 0x500000, -14), (4, 0x600000, -22)]:
            self.assertEqual(self.syscall(56, *args[:i], invalid, *args[i+1:]), error)
        self.assertEqual(self.data[:8], bytes(8))
        self.assertEqual(self.syscall(56, *args), 2)
        self.transition(10, 2, 0)
        self.assertEqual(self.get(258), (1 << 48) | ((DATA+97) << 24) | (STACK+240))
        self.assertEqual(unpack_from("<II", self.data), (2, 2))
        self.assertEqual(self.syscall(186), 2)
        self.transition(11, 1, 2)
        self.assertEqual(self.syscall(202, DATA+4, 0, 2), 0)
        self.transition(11, 2, 2, 1)
        self.assertEqual(self.syscall(39), 1)
        self.transition(0, 2, 1)
        self.assertEqual(self.syscall(60, 42), 0)
        self.transition(12, 1, 0, 2)
        self.assertEqual(self.get(5), 0)
        self.assertEqual(unpack_from("<II", self.data), (2, 0))
        self.assertEqual(self.syscall(56, *args), 3)
        self.transition(10, 3, 0)
        self.assertEqual(self.syscall(218, DATA), 3)
        self.transition(11, 1, 3)
        self.assertEqual(self.syscall(231, 29), 0)
        self.transition(0, 0, 0, 3)
        self.assertEqual(self.get(5), 30)
        self.assertEqual(unpack_from("<II", self.data), (0, 3))

    def test_thread_slots(self):
        for i in range(3):
            self.assertEqual(self.syscall(56, 0x10f00, STACK+64*(i+1)), 2+i)
            self.transition(10, 2+i, 0)
        self.assertEqual(self.syscall(56, 0x10f00, STACK+256), -11)
        self.transition(11, 1, 2)
        for i in range(3):
            self.assertEqual(self.syscall(24), 0)
            self.transition(11, i+2, i+3 if i < 2 else -11)
        self.assertEqual(self.syscall(24), 0)
        self.assertEqual(self.syscall(60, 1), 0)
        self.transition(12, 2, 0, 2)
        self.assertEqual(self.syscall(56, 0x10f00, STACK+256), 5)
        self.transition(10, 5, 0)
        self.assertEqual(self.get(258), STACK+256)
        self.assertEqual(self.syscall(231, 0), 0)
        self.assertEqual(self.get(5), 1)

    def test_thread_futex(self):
        self.assertEqual(self.syscall(56, 0x10f00, STACK+128), 2)
        self.assertEqual(self.syscall(202, DATA, 137, 0, 0, 0, 2), 0)
        self.transition(11, 1, 2, 1)
        for op, count, bits in [(10, 1, 2), (138, 1, 1), (138, 0, 2)]:
            self.assertEqual(self.syscall(202, DATA, op, count, 0, 0, bits), 0)
            self.transition(0, 1, 0)
        self.assertEqual(self.syscall(202, DATA, 138, 1, 0, 0, 3), 1)
        self.transition(11, 2, 0)
        pack_into("<2Q", self.stack, 0, 0, 40000)
        self.assertEqual(self.syscall(202, DATA, 9, 0, STACK, 0, 1), 0)
        self.transition(11, 1, 1, 1)
        self.assertEqual(self.syscall(202, DATA+4, 0, 0, STACK), 0)
        self.transition(11, 2, -110, 1)
        self.assertEqual(self.get(22), 40000)
        self.assertEqual(self.syscall(202, DATA+4, 1, 5), 1)
        self.transition(11, 1, 0)
        self.assertEqual(self.syscall(202, DATA+4, 0, 0), 0)
        self.transition(11, 2, 1, 1)
        self.assertEqual(self.syscall(60, 1), 0)
        self.transition(12, 1, -11, 2)

    def test_unmap_clear_tid(self):
        start = self.arena(4096)
        self.assertEqual(self.syscall(9, 0, 4096, 3, 0x20022, -1), start)
        self.assertEqual(self.syscall(56, 0x1210f00, STACK+32, 0, start), 2)
        self.assertEqual(self.syscall(24), 0)
        self.assertEqual(self.syscall(11, start, 1), 0)
        self.assertEqual(self.syscall(60, 0), 0)
        self.transition(12, 1, 0, 2)
        self.assertEqual(unpack_from("<I", self.data, start-DATA), (2,))

    def ring(self, sq=4, page=4096):
        start = self.arena(page)
        self.assertEqual(self.syscall(425, sq, DATA), 3)
        self.assertEqual(unpack_from("<30I", self.data),
                         (sq, 2*sq, 0, 0, 0, 13, 0, 0, 0, 0,
                          0, 4, 8, 12, 16, 20, 64, 0, 0, 0,
                          24, 28, 32, 36, 40, 256, 44, 0, 0, 0))
        self.assertEqual(self.syscall(9, 0, 256+32*sq, 3, 0x8001, 3, 0), start)
        self.assertEqual(self.syscall(9, 0, 64*sq, 3, 1, 3, 0x10000000), start+page)
        self.rings = start-DATA
        self.entries = self.rings+page
        self.sq = sq
        self.assertEqual(unpack_from("<12I", self.data, self.rings),
                         (0, 0, sq-1, sq, 0, 0, 0, 0, 2*sq-1, 2*sq, 0, 0))
        return start

    def put(self, field, value):
        pack_into("<I", self.data, self.rings+field, value & 0xffffffff)

    def submit(self, number, op=0, fd=-1, addr=0, length=0, offset=0):
        index = number & (self.sq-1)
        slot = self.sq-1-index
        self.put(64+index*4, slot)
        pack_into("<IiQQIIQ24x", self.data, self.entries+64*slot, op, fd, offset, addr,
                  length, 0, ALL-number)
        self.put(4, number+1)

    def completed(self, first, *results):
        for number, result in enumerate(results, first):
            off = self.rings + 256 + 16*(number & (2*self.sq-1))
            self.assertEqual(unpack_from("<QiI", self.data, off), (ALL-number, result, 0))
        tail = (first+len(results)) & 0xffffffff
        for field in (0, 28):
            self.assertEqual(unpack_from("<I", self.data, self.rings+field), (tail,))

    def test_uring_setup(self):
        start = self.arena(4096)
        self.assertEqual(self.syscall(425, 0, DATA), -22)
        self.assertEqual(self.syscall(425, 33, DATA), -22)
        self.assertEqual(self.syscall(425, 1, STACK+137), -14)
        self.assertEqual(self.syscall(426, 3), -9)
        self.assertEqual(self.syscall(427, 3), -9)
        for cq, flags, reserved in [(4, 2, 0), (4, 8, 1), (2, 8, 0), (65, 8, 0)]:
            pack_into("<10I", self.stack, 0, 0, cq, flags, 0, 0, 0, 0, 0, 0, reserved)
            self.assertEqual(self.syscall(425, 3, STACK), -22)
        pack_into("<3I", self.stack, 0, 0, 6, 8)
        self.assertEqual(self.syscall(425, 3, STACK), 3)
        self.assertEqual(unpack_from("<3I", self.stack), (4, 8, 8))
        self.assertEqual(self.syscall(425, 3, DATA), -24)
        self.assertEqual(self.syscall(426, 3, 1), -22)
        for size, prot, flags, offset in [(383, 3, 1, 0), (384, 1, 1, 0), (384, 3, 2, 0),
                                          (4097, 3, 1, 0), (384, 3, 1, 4096),
                                          (255, 3, 1, 0x10000000)]:
            self.assertEqual(self.syscall(9, 0, size, prot, flags, 3, offset), -22)
        self.assertEqual(self.syscall(9, 0, 384, 3, 1, 3, 0x8000000), start)
        self.assertEqual(self.syscall(9, 0, 384, 3, 1, 3), -16)
        self.assertEqual(self.syscall(3, 3), 0)
        pack_into("<3I", self.data, 0, 0, 123, 24)
        self.assertEqual(self.syscall(425, 123, DATA), 3)
        self.assertEqual(unpack_from("<3I", self.data), (32, 64, 24))
        self.assertEqual(self.syscall(427, 3, 0, DATA, 1), -95)
        self.assertEqual(self.syscall(427, 3, 8, DATA, 1), -22)
        self.assertEqual(self.syscall(427, 3, 8, DATA+256, 257), -22)
        self.assertEqual(self.syscall(427, 3, 8, STACK, 256), -14)
        self.assertEqual(self.syscall(427, 3, 8, DATA+256, 256), 0)
        self.assertEqual(self.data[256:272], bytes((23, 24))+bytes(14))
        for i in range(24):
            self.assertEqual(unpack_from("<BBHI", self.data, 272+8*i),
                             (i, 0, int(i in (0, 1, 2, 22, 23)), 0))

    def test_uring_batch(self):
        self.ring(8, 16384)
        self.grant()
        self.assertEqual(self.syscall(2, DATA), 4)
        r, w = self.pipe()
        pack_into("<4Q", self.data, 0, STACK+8, 2, DATA+48, 3)
        self.submit(0)
        self.submit(1, 1, 4, DATA, 2, 1)
        self.submit(2, 2, w, DATA, 2)
        self.submit(3, 22, r, STACK+16, 6)
        self.submit(4, 22, 4, STACK+21, 2, ALL)
        self.submit(5, 22, 4, STACK+23, 3, ALL)
        self.submit(6, 23, 1, STACK+16, 10, ALL)
        self.submit(7, 23, 2, 0x400000, 4)
        self.assertEqual(self.syscall(426, 3, 1), 1)
        self.completed(0, 0)
        self.assertEqual(self.syscall(426, 3, 8, 8, 1, 0, 8), 7)
        self.completed(0, 0, 4, 5, 5, 2, 3, 10, 4)
        self.assertEqual(self.out[:10], b"2345\00012345")
        self.assertEqual(self.out[32768:32772], b"code")
        self.assertEqual(self.syscall(0, 4, DATA, 1), 0)

    def test_uring_errors(self):
        start = self.ring(8)
        self.submit(0, 0x100 | 23, 1, 0x400000, 2)
        self.submit(1, 3, 1, 0x400000, 2)
        self.submit(2, 22, 0, start, 1)
        self.submit(3, 22, 0, start+4096, 1)
        self.submit(4, 22, 18, STACK, 1)
        self.submit(5, 1, 0, STACK, 65)
        self.submit(6, 22, 0, STACK, 4, 1)
        self.submit(7, 22, 0, STACK+255, 2)
        self.assertEqual(self.syscall(426, 3, 8), 8)
        self.completed(0, -22, -95, -14, -14, -9, -22, -29, -14)
        self.assertEqual((self.get(8), self.get(6)), (0, 0))
        self.assertEqual(self.syscall(10, start, 4096, 1), -16)
        self.assertEqual(self.syscall(9, start, 4096, 3, 0x32, -1), -16)
        self.assertEqual(self.syscall(11, start+4096, 1), 0)
        self.assertEqual(self.syscall(9, 0, 4096, 3, 0x22, -1), start+4096)
        self.assertEqual(self.syscall(426, 3, 1), -22)
        self.assertEqual(self.syscall(9, 0, 512, 3, 1, 3, 0x10000000), -16)
        self.assertEqual(self.syscall(3, 3), 0)
        self.assertEqual(self.syscall(10, start, 4096, 1), 0)
        self.assertEqual(self.syscall(426, 3), -9)

    def test_uring_cursors(self):
        self.ring(2)
        self.assertEqual(self.syscall(426, 3, 0, 1, 1), -11)
        self.submit(0, 23, 1, 0x400000, 4)
        self.submit(1)
        for field, invalid in [(0, 1), (4, 3), (8, 3), (12, 3), (24, 1), (28, 1),
                               (32, 4), (36, 3), (68, 2)]:
            original, = unpack_from("<I", self.data, self.rings+field)
            self.put(field, invalid)
            self.assertEqual(self.syscall(426, 3, 2), -22)
            self.put(field, original)
        for args in [(2, 5, 1), (2, 1, 2), (2, 0, 0, DATA)]:
            self.assertEqual(self.syscall(426, 3, *args), -22)
        self.assertEqual(self.get(6), 0)
        self.assertEqual(self.syscall(426, 3, 2), 2)
        self.assertEqual(self.out[:4], b"code")
        self.submit(2)
        self.submit(3)
        self.assertEqual(self.syscall(426, 3, 2), 2)
        self.submit(4)
        self.submit(5)
        self.assertEqual(self.syscall(426, 3, 2), -16)
        self.completed(0, 4, 0, 0, 0)
        self.put(24, 1)
        self.assertEqual(self.syscall(426, 3, 2), 1)
        self.completed(1, 0, 0, 0, 0)
        self.put(24, 0)
        self.assertEqual(self.syscall(426, 3, 1), -22)
        self.put(24, 5)
        self.assertEqual(self.syscall(426, 3, 1), 1)
        self.completed(5, 0)

    def test_uring_wrap_poll(self):
        self.ring(2)
        spin = 0xffffffff
        pack_into("<3Q", self.state, 8*117, spin, spin, spin)
        for field in (0, 4, 24, 28):
            self.put(field, spin)
        pack_into("<ihh", self.data, 0, 3, 5, 0)
        ep = self.syscall(291)
        pack_into("<IQ", self.stack, 0, 1, 456)
        self.assertEqual(self.syscall(233, ep, 1, 3, STACK), 0)
        self.assertEqual(self.syscall(7, DATA, 1), 1)
        self.assertEqual(unpack_from("<ihh", self.data), (3, 5, 4))
        self.assertEqual(self.syscall(232, ep, STACK, 1), 0)
        self.submit(spin)
        self.submit(spin+1)
        self.assertEqual(self.syscall(426, 3, 2, 1, 1), 2)
        self.completed(spin, 0, 0)
        self.assertEqual(self.syscall(7, DATA, 1), 1)
        self.assertEqual(unpack_from("<ihh", self.data), (3, 5, 5))
        self.assertEqual(self.syscall(232, ep, STACK, 1), 1)
        self.assertEqual(unpack_from("<IQ", self.stack), (1, 456))
        self.put(24, 1)
        self.assertEqual(self.syscall(232, ep, STACK, 1), 0)
        self.put(24, spin)
        self.assertEqual(self.syscall(232, ep, STACK, 1), 1)
        self.assertEqual(unpack_from("<IQ", self.stack), (8, 456))
        self.assertEqual(self.syscall(3, 3), 0)
        self.assertEqual(self.syscall(425, 1, DATA+256), 3)
        self.assertEqual(self.syscall(232, ep, STACK, 1), 0)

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

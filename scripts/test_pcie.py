"""An independent ECAM peer with readback faults and delayed VT-d fences."""
from struct import pack_into, unpack_from
import unittest

from pcie import ACTIVE, CLOSED, INVALIDATE, QUARANTINE, Aperture, engine, words

BASE = 0x1000000000
LIMIT = BASE + (32 << 30)
OWNER = (5, 9, 17)
REQUESTER = (0x100, *OWNER)
GRANT = (*REQUESTER, BASE, LIMIT)
WPR2 = (24 << 30) - (256 << 20)
CTRL = 0x190


class Port:
    fault = None

    def __init__(self):
        self.page = bytearray(4096)
        self.writes = []
        self.remapped = self.blocked = False
        self.drains = 0
        self.grant = GRANT
        # A non-monotonic list. The first ReBAR entry describes BAR3.
        self.config(0, 0x268410de, 0xa5100103, 0x030000a1, 0x00800000,
                    0x92000000, 0xc000000c, 0, 0xb000000c)
        self.config(0x100, 0x30010001)
        self.config(0x300, 0x18010003)
        self.config(0x180, 0x00010015, 0x400, 0x643, 0x81000, 0x801)

    def config(self, off, *values):
        pack_into(f"<{len(values)}I", self.page, off, *values)

    def read(self, offset):
        return unpack_from("<I", self.page, offset)[0]

    def resources(self):
        return self.grant

    def snapshot(self, bdf):
        assert bdf == self.grant[0]
        return bytes(self.page)

    def write(self, bdf, offset, width, value):
        assert bdf == self.grant[0]
        assert offset in (4, 0x14, 0x18, CTRL)
        assert width == (2 if offset == 4 else 4)
        if offset == 4 and value & 4:
            assert self.remapped
        if offset != 4:
            assert self.read(4) & 7 == 0
        self.writes.append((offset, width, value))
        if self.fault == len(self.writes):
            self.page[8] ^= 1
            return
        if self.fault == "lost":
            raise TimeoutError("missing completion")
        pack_into("<H" if width == 2 else "<I", self.page, offset, value)
        if offset == CTRL:
            self.config(0x14, 12, self.read(0x18) & ~7)

    def remap(self, owner):
        assert self.read(4) & 7 == 2 and self.read(CTRL) == 0xf01
        assert self.read(0x18) << 32 == self.grant[4] and self.read(0x14) == 12
        self.remapped = True
        return (*owner[:-1], 19) if self.fault == "remap" else owner

    def quarantine(self, owner):
        assert owner == self.grant[:4]
        self.blocked = True

    def drain(self, owner):
        assert self.read(4) & 7 == 0
        self.drains += 1
        if self.fault == "drain":
            return None
        self.remapped = False
        return owner


class Resizable(unittest.TestCase):
    def test_boot(self):
        port = Port()
        bar = Aperture(port, OWNER)
        with self.assertRaises(ValueError):
            bar.wc_address(0, 4096)
        bar.start()
        self.assertEqual(port.writes, [(4, 2, 0x100), (CTRL, 4, 0xf01), (0x18, 4, 16),
                                       (0x14, 4, 12), (4, 2, 0x102), (4, 2, 0x106)])
        self.assertEqual(port.read(4), 0xa5100106)
        self.assertEqual(bar.pending, ACTIVE)
        for offset, size in ((0, WPR2), (8192, 4096), (WPR2-4096, 4096)):
            self.assertEqual(bar.wc_address(offset, size), BASE+offset)
        for offset, size in ((0, 0), (1, 4096), (0, 8), (WPR2, 4096), (24 << 30, 4096),
                             (WPR2-4096, 8192), (0, 1 << 63), ((1 << 64)-4096, 8192)):
            with self.assertRaises(ValueError):
                bar.wc_address(offset, size)
        self.assertEqual(engine().call("map_bar", bytes(bar.state), words((0x108, *OWNER), 4), 0, 4096), 0)
        port.fault = "drain"
        self.assertFalse(bar.close())
        self.assertEqual(bar.pending, INVALIDATE)
        with self.assertRaises(ValueError):
            bar.wc_address(0, 4096)
        port.fault = None
        self.assertTrue(bar.close())
        self.assertTrue(bar.close())
        self.assertEqual((bar.pending, len(port.writes), port.drains), (CLOSED, 7, 2))
        self.assertFalse(port.remapped)
        self.assertEqual(port.read(4), 0xa5100100)
        with self.assertRaises(ValueError):
            bar.start()

    def test_admission(self):
        for index, value in ((0, 0), (0, 0x101), (0, 65536), (1, 0), (1, 65536),
                             (2, 0), (2, 1048576), (3, 0), (4, 0), (4, BASE+4096),
                             (4, 1 << 47), (5, BASE+(24 << 30))):
            port = Port()
            grant = list(GRANT)
            grant[index] = value
            port.grant = tuple(grant)
            with self.assertRaises(ValueError):
                Aperture(port, port.grant[1:4]).start()
            self.assertFalse(port.writes)
        with self.assertRaises(ValueError):
            Aperture(Port(), (5, 9, 18))

    def test_capabilities(self):
        bad = ((0, 0xffffffff), (4, 4), (8, 0x02000001), (12, 0x10000), (16, 4),
               (0x14, 8), (0x14, 4), (0x100, 0x30210001), (0x100, 0x08010001),
               (0x100, 0x10010001), (0x100, 0xffc10001), (0x300, 0x10010003),
               (0x180, 0x10001), (0x180, 0x20015), (0x180, 0x18410015),
               (0x188, 0x603), (0x188, 0x623), (0x188, 0x6e3), (0x188, 0x641),
               (0x188, 0x642), (0x18c, 0x1000), (0x18c, 0x80000),
               (CTRL, 0x807), (CTRL, 0x802), (CTRL, 0x803), (CTRL, 0x1f01))
        for offset, value in bad:
            with self.subTest(offset=offset, value=value):
                port = Port()
                port.config(offset, value)
                with self.assertRaises(ValueError):
                    Aperture(port, OWNER).start()
                self.assertFalse(port.writes)
        port = Port()
        port.config(0x180, 0x80010015)
        port.config(0x800, 0x10015, 0x81000, 0x821)
        with self.assertRaises(ValueError):
            Aperture(port, OWNER).start()
        for length in (0, 255, 4080, 4095, 4097):
            self.assertFalse(engine().call("reserve", bytearray(128), words(GRANT, 6),
                                           bytes(Port().page).ljust(length, b"0")[:length], bytearray(24)))

    def test_faults(self):
        for fault in (*range(1, 8), "remap", "lost"):
            with self.subTest(fault=fault):
                port = Port()
                port.fault = fault
                bar = Aperture(port, OWNER)
                with self.assertRaises(OSError):
                    bar.start()
                    bar.close()
                self.assertTrue(port.blocked)
                self.assertEqual(bar.pending, QUARANTINE)
                self.assertFalse(bar.close())
                with self.assertRaises(ValueError):
                    bar.wc_address(0, 4096)
                self.assertEqual(port.drains, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

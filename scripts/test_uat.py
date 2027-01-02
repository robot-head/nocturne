"""Compare independent AGX and DART walks over the same physical grants."""
from dataclasses import replace
from struct import pack_into, unpack_from
import unittest

from apple_agx_dcp import Grant, PAGE
from uat import Context, Region, engine, words


G = Grant(11, 7, 0, 82, 0x400000, tuple(0x100000+i*PAGE for i in range(10)))


def owner(ctx):
    return (ctx.stream, ctx.epoch, ctx.ctx, ctx.pages[9])


def read(ctx, offset):
    return unpack_from("<Q", ctx.ram, offset)[0]


class UAT(unittest.TestCase):
    def test_install(self):
        r = Region()
        r.roots[7*16+8:8*16] = b"firmware"
        c = Context(r, 6, G)
        root = 0x800000000+7*0x4000000+0x100000
        self.assertEqual(c.ttbr, (7 << 48) | root | 1)
        self.assertEqual(r.read(7), c.ttbr)
        self.assertEqual(read(c, 0), (root+PAGE) | 3)
        self.assertEqual(read(c, PAGE), (root+2*PAGE) | 3)
        tile = 2*PAGE+8*(G.pages[9] >> 14)
        self.assertEqual(read(c, tile), 0)
        with self.assertRaises(OSError):
            c.resolve(9, 0, 1)
        for i in range(9):
            pa = c.resolve(i, 0, PAGE)
            self.assertEqual(pa, root+0xf00000+i*PAGE)
            self.assertEqual(c.resolve(i, PAGE-1, 1), pa+PAGE-1)
            with self.assertRaises(OSError):
                c.resolve(i, PAGE-1, 2)
            if i in (1, 4, 6, 7, 8):
                self.assertEqual(c.resolve(i, 0, 4, True), pa)
            else:
                with self.assertRaises(OSError):
                    c.resolve(i, 0, 4, True)
        c.lend()
        self.assertEqual(c.resolve(9, 0, PAGE), root+0xf00000+9*PAGE)
        self.assertEqual(read(c, tile), c.resolve(9, 0, 1) | 0xa0000000000c0b)
        with self.assertRaises(OSError):
            c.resolve(9, 0, 1, True)
        with self.assertRaises(OSError):
            c.lend()
        c.reclaim()
        self.assertEqual(read(c, tile), 0)
        with self.assertRaises(OSError):
            c.resolve(9, 0, 1)
        with self.assertRaises(OSError):
            c.reclaim()
        c.retire(owner(c))
        self.assertEqual(list(r.trace), [7 << 48]*4)
        self.assertEqual(r.read(7), 0)
        self.assertEqual(r.roots[7*16+8:8*16], b"firmware")
        self.assertFalse(any(c.ram))
        self.assertFalse(r.active)
        self.assertFalse(r.bank.enabled)

    def test_high_user(self):
        pages = tuple((1 << 42)-(11-i)*PAGE for i in range(10))
        # DART occupies the same numeric IOVA range as UAT in this profile.
        r = Region()
        r.bank.regs[8] = 42 << 24 | 42 << 16
        c = Context(r, 9, replace(G, pages=pages))
        self.assertEqual(read(c, 63*8) & 3, 3)
        self.assertEqual(read(c, 2*PAGE-8) & 3, 3)
        c.lend()
        self.assertTrue(c.resolve(9, PAGE-1, 1))
        c.retire(owner(c))
        self.assertFalse(r.active)

    def test_grant(self):
        for change in (dict(epoch=0), dict(context=64), dict(context=0),
                       dict(pages=(*G.pages[:-1], 0)), dict(pages=(*G.pages[:-1], 1 << 42)),
                       dict(pages=(*G.pages[:-1], 1 << 25)),
                       dict(pages=(*G.pages[:-1], G.pages[4])),
                       dict(pages=(*G.pages[:-1], 0x202000))):
            with self.assertRaises(ValueError):
                Context(Region(), 2, replace(G, **change))
        c = Context(Region(), 2, G)
        g = list(unpack_from("<24Q", c.grant))
        driver = engine()
        for value in (g[14], g[3], g[3]+PAGE, g[3]+2*PAGE, g[23]+4096, 1 << 42):
            bad = words(*g[:-1], value)
            self.assertEqual(driver.call("root", bad), 0)
        for size in (0, 3*PAGE-8, 3*PAGE+8):
            self.assertEqual(driver.call("install", bytearray(size), c.grant), 0)
        snapshot = bytes(c.ram)
        self.assertEqual(driver.call("install", c.ram, c.grant), 0)
        self.assertEqual(c.ram, snapshot)
        c.retire(owner(c))

    def test_isolation(self):
        r = Region()
        a = Context(r, 2, G)
        with self.assertRaises(ValueError):
            Context(r, 2, replace(G, context=3, epoch=12))
        with self.assertRaises(ValueError):
            Context(r, 5, replace(G, epoch=12))
        b = Context(r, 3, replace(G, context=3))
        a.lend()
        b.lend()
        self.assertNotEqual(a.resolve(9, 0, 1), b.resolve(9, 0, 1))
        self.assertNotEqual(a.ttbr, b.ttbr)
        with self.assertRaises(OSError):
            a.retire(owner(b))
        self.assertEqual(engine().call("access", bytes(a.ram), a.grant, b.ttbr, G.pages[9], 1, 0), 0)
        self.assertEqual(engine().call("tile", a.ram, b.grant, b.ttbr, 0), 0)
        key = [a.stream, a.epoch, a.ttbr, 0, a.ctx << 48]
        for i in range(5):
            copy = key.copy()
            copy[i] ^= 1
            self.assertEqual(engine().call("retire", a.ram, a.grant, words(*copy)), 0)
        a.retire(owner(a))
        self.assertTrue(b.resolve(9, 0, 1))
        b.reclaim()
        with self.assertRaises(ValueError):
            Context(r, 2, G)
        newer = Context(r, 2, replace(G, epoch=12))
        with self.assertRaises(OSError):
            newer.retire(owner(a))
        newer.retire(owner(newer))
        b.retire(owner(b))

    def test_tables(self):
        for slot in (0, PAGE, 2*PAGE+8*(G.pages[9] >> 14)):
            c = Context(Region(), 2, G)
            c.lend()
            pack_into("<Q", c.ram, slot, read(c, slot) ^ PAGE)
            with self.assertRaises(OSError):
                c.resolve(9, 0, PAGE)
            with self.assertRaises(OSError):
                c.reclaim()
            self.assertIn(9, c.leases)
            self.assertTrue(c.quarantined)

    def test_held(self):
        class Miss(Region):
            wrong = False

            def invalidate(self, asid):
                return super().invalidate(asid) ^ int(self.wrong)
        r = Miss()
        c = Context(r, 3, G)
        c.lend()
        r.wrong = True
        with self.assertRaises(OSError):
            c.reclaim()
        self.assertEqual(len(c.space.leases), 10)
        self.assertIs(r.active[c.ctx], c)
        with self.assertRaises(OSError):
            c.retire(owner(c))
        with self.assertRaises(OSError):
            c.resolve(9, 0, 1)
        with self.assertRaises(ValueError):
            Context(r, 4, replace(G, epoch=12))


if __name__ == "__main__":
    unittest.main()

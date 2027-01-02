"""Exercise DART2 leaves and the T8110 register protocol without physical MMIO."""
from dataclasses import replace
from struct import pack_into, unpack_from
import unittest

from dart import (Bank, Space, PAGE, READ, WRITE, BOTH, ONLINE, PUBLISH, DRAIN,
                  POISON, WAIT, RETIRED, BUSY, RELEASED, words)

OWNER = (3, 7, 37)
BASE = 0x400000
POOL = 0x810000000
TABLE = 0x800000000


def word(raw, n):
    return unpack_from("<Q", raw, 8*n)[0]


class DART(unittest.TestCase):
    def test_order(self):
        bank = Bank()
        s = Space(OWNER, bank=bank)
        self.assertEqual(bank.enabled, {37})
        self.assertEqual(list(bank.trace), [
            (0xc24, 32), "dmb", (0x1494, 0x800001), (0x1094, 1), "dmb",
            (0x80, 0x125), "dmb", (0xc04, 32), "dmb"])
        self.assertEqual(len(s.ram), 5*PAGE)
        self.assertEqual([word(s.ram, i) for i in range(4)],
                         [0x80000401, 0x80000801, 0x80000c01, 0x80001001])
        self.assertFalse(any(s.ram[32:]))
        s.close()
        s.close()
        self.assertEqual(s.phase, RETIRED)
        self.assertFalse(any(s.ram))
        self.assertFalse(bank.enabled)
        self.assertFalse(bank.reserved)
        self.assertEqual(list(bank.trace)[-7:], [
            (0xc24, 32), "dmb", (0x1494, 0), (0x1094, 0), "dmb", (0x80, 0x125), "dmb"])
        with self.assertRaises(OSError):
            s.map(BASE, PAGE, BOTH)
        with self.assertRaises(ValueError):
            Space(OWNER, bank=bank)
        Space((3, 8, 37), bank=bank).close()

    def test_grants(self):
        for key in ((0, 2, 1), (1, 0, 1), (1, 2, 256), (1, 2, -1)):
            with self.assertRaises(ValueError):
                Space(key)
        for bad in (dict(table=0), dict(pool=POOL+4096), dict(start=0), dict(size=0),
                    dict(pool=TABLE+PAGE), dict(table=POOL+PAGE),
                    dict(pool=(1 << 42)-PAGE), dict(table=1 << 42),
                    dict(start=(1 << 36)-PAGE), dict(size=0x10000000)):
            with self.assertRaises(ValueError):
                Space(OWNER, **bad)
        for addr, value in ((0, 12 << 24), (8, 36 << 24 | 37 << 16), (12, 37),
                            (12, 257), (0x200, 1), (0x1094, 2), (0x1494, 1),
                            (0x100, BUSY), (0x80, BUSY)):
            bank = Bank()
            bank.regs[addr] = value
            with self.assertRaises(ValueError):
                Space(OWNER, bank=bank)
            self.assertFalse(bank.trace)

    def test_streams(self):
        bank = Bank()
        first = Space(OWNER, bank=bank)
        for key, extra in ((OWNER, {}), ((3, 7, 38), {}),
                           ((3, 7, 38), dict(table=TABLE+0x1000000)),
                           ((3, 7, 38), dict(pool=POOL+0x10000000))):
            with self.assertRaises(ValueError):
                Space(key, bank=bank, **extra)
        second = Space((4, 7, 255), bank=bank, table=TABLE+0x1000000, pool=POOL+0x10000000)
        a = first.map(BASE, PAGE, READ)
        b = second.map(BASE, PAGE, READ)
        self.assertEqual(bank.enabled, {37, 255})
        self.assertIn((0xc1c, 0x80000000), bank.trace)
        self.assertNotEqual(first.access(a, BASE, 1, READ), second.access(b, BASE, 1, READ))
        with self.assertRaises(OSError):
            first.access(b, BASE, 1, READ)
        with self.assertRaises(OSError):
            second.drain(a)
        first.drain(a)
        first.close()
        self.assertEqual(bank.enabled, {255})
        second.drain(b)
        second.close()

    def test_rights(self):
        for mode, deny in ((READ, 4), (WRITE, 8), (BOTH, 0)):
            s = Space(OWNER)
            l = s.map(BASE, 2*PAGE, mode)
            self.assertEqual(word(s.ram, 2048+256), 0xfff0081000001 | deny)
            for req in (READ, WRITE, BOTH):
                if req & mode == req:
                    self.assertEqual(s.access(l, BASE+1, 2*PAGE-1, req), POOL+1)
                else:
                    with self.assertRaises(OSError):
                        s.access(l, BASE, 2, req)
            n = s.map(BASE+2*PAGE, PAGE, mode)
            for addr, size in ((BASE, 0), (BASE-1, 2), (BASE+2*PAGE-1, 2),
                               (BASE, 2*PAGE+1), (BASE, (1 << 64)-1)):
                with self.assertRaises(OSError):
                    s.access(l, addr, size, mode)
            with self.assertRaises(OSError):
                s.close()
            with self.assertRaises(OSError):
                s.drain(replace(l, size=PAGE))
            s.drain(l)
            self.assertEqual(word(s.ram, 2048+256), 0)
            fresh = s.map(BASE, 2*PAGE, mode)
            with self.assertRaises(OSError):
                s.drain(l)
            self.assertGreater(fresh.serial, l.serial)
            s.drain(fresh)
            s.drain(n)
            s.close()

    def test_crossing(self):
        start = (27 << 36)+(1 << 25)-PAGE
        s = Space(OWNER, bank=Bank(va_bits=42), start=start, size=2*PAGE)
        self.assertEqual(s.bank.regs[0x1094], 9)
        self.assertEqual(len(s.ram), 4*PAGE)
        self.assertEqual(word(s.ram, 27), 0x80000401)
        self.assertEqual(word(s.ram, 2048), 0x80000801)
        self.assertEqual(word(s.ram, 2049), 0x80000c01)
        l = s.map(start, 2*PAGE, BOTH)
        self.assertEqual(s.access(l, start+PAGE-1, 2, BOTH), POOL+PAGE-1)
        self.assertEqual(word(s.ram, 6143), 0xfff0081000001)
        self.assertEqual(word(s.ram, 6144), 0xfff0081000401)
        s.ram[27*8] ^= 1
        with self.assertRaises(OSError):
            s.access(l, start, 4, READ)
        with self.assertRaises(OSError):
            s.drain(l)
        self.assertEqual(s.phase, POISON)
        self.assertIn(l.serial, s.leases)

    def test_bounds(self):
        s = Space(OWNER)
        for base, size, mode in ((BASE, 4096, 1), (BASE, 0, 1), (BASE, PAGE, 4),
                                 (BASE, PAGE, 0), (BASE-4096, PAGE, 3),
                                 (0x8000000, PAGE, 1), (1 << 63, PAGE, 1)):
            with self.assertRaises(OSError):
                s.map(base, size, mode)
        all_slots = [s.map(BASE+i*PAGE, PAGE, 1) for i in range(16)]
        for base in (BASE, BASE+16*PAGE):
            with self.assertRaises(OSError):
                s.map(base, PAGE, WRITE)
        self.assertEqual(s.phase, ONLINE)
        for lease in reversed(all_slots):
            s.drain(lease)
        s.close()

    def test_stale(self):
        s = Space(OWNER)
        loan = s.map(BASE, 2*PAGE, READ)
        q = [*OWNER, DRAIN, loan.serial, BASE, 2*PAGE, READ]
        old = bytes(s.ram)
        for i in range(8):
            changed = q.copy()
            changed[i] ^= 1
            self.assertEqual(s.driver.call("update", s.state, words(*changed), s.ram), 0)
            self.assertEqual(s.ram, old)
        self.assertEqual(s.driver.call("update", s.state, words(*q), s.ram), DRAIN)
        self.assertEqual(s.phase, DRAIN)
        self.assertEqual(word(s.state, 16), loan.serial)
        self.assertEqual(word(s.ram, 2048+256), 0)
        sample = [*OWNER, 3, 0, 0x800001, 1, 0, 0, 0]
        for i in range(4):
            changed = sample.copy()
            changed[i] ^= 1
            self.assertEqual(s.driver.call("observe", s.state, words(*changed), s.ram), 0)
        self.assertEqual(s.driver.call("update", s.state,
                         words(*OWNER, PUBLISH, 0, BASE, PAGE, 1), s.ram), 0)
        sample[4] = BUSY
        self.assertEqual(s.driver.call("observe", s.state, words(*sample), s.ram), WAIT)
        self.assertEqual(word(s.state, 16), loan.serial)
        sample[4] = 0
        self.assertEqual(s.driver.call("observe", s.state, words(*sample), s.ram), RELEASED)
        self.assertEqual(word(s.state, 16), 0)

    def test_poison(self):
        for reg, val in ((0x100, BUSY | 37 << 20 | 0x20), (0x1094, 3), (0x1494, 0)):
            s = Space(OWNER)
            l = s.map(BASE, PAGE, READ)
            s.bank.regs.update({reg: val, 0x170: BASE, 0x174: 7})
            with self.assertRaises(OSError):
                s.access(l, BASE, 1, READ)
            self.assertEqual(s.phase, POISON)
            self.assertFalse(s.bank.enabled)
            if reg == 0x100:
                self.assertEqual(word(s.state, 13), val)
                self.assertEqual(word(s.state, 14), (7 << 32) | BASE)
            with self.assertRaises(OSError):
                s.drain(l)

    def test_corrupt(self):
        for idx in (0, 2048+257):
            s = Space(OWNER)
            l = s.map(BASE, 2*PAGE, READ)
            pack_into("<Q", s.ram, idx*8, word(s.ram, idx) ^ 0x400)
            snapshot = bytes(s.ram)
            with self.assertRaises(OSError):
                s.access(l, BASE, 2*PAGE, READ)
            with self.assertRaises(OSError):
                s.drain(l)
            self.assertEqual(s.ram, snapshot)
            self.assertEqual(s.phase, POISON)
            self.assertFalse(s.bank.enabled)
        s = Space(OWNER)
        s.ram[(2048+257)*8] = 1
        with self.assertRaises(OSError):
            s.map(BASE, 2*PAGE, WRITE)
        self.assertEqual(word(s.ram, 2048+256), 0)

    def test_timeout(self):
        s = Space(OWNER)
        s.bank.delay = 63
        l = s.map(BASE, PAGE, READ)
        s.bank.delay = 64
        with self.assertRaises(OSError):
            s.drain(l)
        self.assertEqual(s.phase, POISON)
        self.assertEqual(word(s.state, 12), 64)
        self.assertEqual(word(s.state, 16), l.serial)
        self.assertFalse(s.bank.enabled)
        self.assertIn(37, s.bank.reserved)
        with self.assertRaises(OSError):
            s.map(BASE, PAGE, READ)


if __name__ == "__main__":
    unittest.main()

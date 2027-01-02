"""Page-by-page oracle independent of the AArch64 extent sweep."""
import random
import struct
import unittest

import local_library
from apple_boot import EXPORTS

PAGE = 1 << 14
BASE = 0x800000000
END = 1 << 48
DEFAULT = (0x8132, BASE, 128*PAGE, BASE+PAGE, 124*PAGE, BASE+3*PAGE+1,
           BASE+6*PAGE, PAGE+1, BASE+18*PAGE, 4*PAGE)


def words(items):
    return struct.pack(f"<{len(items)}Q", *items)


def aic3(strides=(0, 0, 0), event=0x38000, size=0x40000):
    return (words([0, 0, 0, 0, 0x23b100000, size, 0, 0, event]).ljust(600, b"\0")
            +words([3, 0x30, 0x38, 0x10000, *strides]))


def oracle(args, regions):
    _, base, size, first, span, heap, image, length, video, pitch = args
    pages = {}
    for a in range(base, base+size, PAGE):
        pages[a] = 1 if a >= heap and a+PAGE <= first+span else 2
        if a < image+length and image < a+PAGE:
            pages[a] = 2
        if pages[a] == 1 and a < video+pitch and video < a+PAGE:
            pages[a] = 2 if (video | pitch) % PAGE else 4
    for start, count, kind in regions:
        for a in range(start//PAGE*PAGE, start+count, PAGE):
            pages[a] = kind
    if sum(k == 4 for k in pages.values())*PAGE != pitch:
        pages = {a: (2 if k == 4 else k) for a, k in pages.items()}
    if 1 not in pages.values():
        return b""
    runs = []
    for a, value in sorted(pages.items()):
        if runs and runs[-1][0]+runs[-1][1] == a and runs[-1][2] == value:
            runs[-1][1] += PAGE
        else:
            runs.append([a, PAGE, value])
    return b"".join(struct.pack("<QQIH2x", *entry, 14) for entry in runs)


class Apple(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = local_library.load("nucleus/apple", "apple", EXPORTS, ("nucleus/firmware", "nucleus"))

    def test_shootdown(self):
        command = bytearray(16)
        for source, target, rr, dest in ((1, 0, 1, 0), (0x102, 0x107, 1, 7),
                                         (0x100, 0x2ff, 2, 0x200ff), (0x301, 4, 2, 4)):
            for va in (0, PAGE, 0x40004000, END-PAGE):
                self.assertEqual(self.api.call("shootdown", source, target, 53, va, command), rr)
                self.assertEqual(command, words([dest, (53 << 48) | (va >> 12)]))
        saved = bytes(command)
        for args in ((0, 0, 1, PAGE), (0x10000, 1, 1, PAGE), (0, 0x10000, 1, PAGE),
                     (0, 1, 0, PAGE), (0, 1, 256, PAGE), (0, 1, 1, 4096), (0, 1, 1, END)):
            self.assertFalse(self.api.call("shootdown", *args, command))
            self.assertEqual(command, saved)

    def run_map(self, regions=(), args=DEFAULT, capacity=24576):
        data = bytearray(b"\xaa"*capacity)
        claims = words([x for region in regions for x in region])
        n = self.api.call("layout", words(args), claims, data)
        if n:
            self.assertEqual(data[n:], b"\xaa"*(capacity-n))
        return bytes(data[:n])

    def test_nested_and_touching(self):
        rows = [(BASE+18*PAGE+8, 8, 2), (BASE+7*PAGE+3, PAGE, 2),
                (BASE+8*PAGE, 2*PAGE, 2), (PAGE, PAGE, 3),
                (END-PAGE, PAGE, 3), (3*PAGE, PAGE, 3), (2*PAGE, PAGE, 3)]
        expected = oracle(DEFAULT, rows)
        self.assertEqual(self.run_map(rows+rows), expected)
        self.assertEqual(self.run_map(rows, capacity=len(expected)), expected)
        self.assertFalse(self.run_map(rows, capacity=len(expected)-1))
        self.assertFalse(self.run_map(rows, capacity=0))

    def test_headers(self):
        self.assertEqual(self.run_map(), oracle(DEFAULT, []))
        for i in range(10):
            self.assertFalse(self.run_map(args=DEFAULT[:i]))
            args = list(DEFAULT)
            args[i] = (1 << 64)-1
            self.assertFalse(self.run_map(args=args))
        for i, value in enumerate(DEFAULT):
            if i not in (5, 7, 8, 9):
                args = list(DEFAULT)
                args[i] = value+1
                self.assertFalse(self.run_map(args=args))
        for pair in ((0, PAGE), (BASE, 0), (BASE-1, PAGE), (BASE+128*PAGE, 1)):
            self.assertFalse(self.run_map(args=DEFAULT[:-2]+pair))

    def test_reject_invalid_claims(self):
        for row in ((PAGE,), (PAGE, PAGE), (1, 8, 2), (BASE, 0, 2),
                    (BASE, PAGE, 1), (BASE, PAGE, 4), (BASE, PAGE, 3),
                    (BASE-PAGE, 2*PAGE, 3), (BASE+128*PAGE-1, 2, 2),
                    (END-PAGE, 2*PAGE, 3), (END, PAGE, 3), (PAGE, 1, 3),
                    (PAGE-1, PAGE, 3), (0, PAGE, 3), (BASE, DEFAULT[2], 2)):
            self.assertFalse(self.run_map([row]), row)

    def test_randomized(self):
        rng = random.Random(0x8132)
        for _ in range(512):
            rows = []
            args = list(DEFAULT)
            args[5] = args[3]+rng.randrange(args[4]-PAGE)
            args[6] = args[3]+rng.randrange(120)*PAGE
            args[7] = rng.randrange(1, 4*PAGE+1)
            args[8] += rng.choice([0, 0, 1])
            for i in range(rng.randrange(70)):
                if rng.randrange(4):
                    start = BASE+rng.randrange(120*PAGE)
                    rows.append((start, rng.randrange(1, 8*PAGE+1), 2))
                else:
                    rows.append((PAGE*rng.randint(1, 200), PAGE*rng.randint(1, 8), 3))
            self.assertEqual(self.run_map(rows, args), oracle(args, rows))

    def test_count_bound(self):
        args = (0x8132, BASE, 1024*PAGE, BASE, 1024*PAGE, BASE, BASE, PAGE, 0, 0)
        rows = [(BASE+(i*2+2)*PAGE, 1, 2) for i in range(448)]
        self.assertEqual(self.run_map(rows, args), oracle(args, rows))
        self.assertFalse(self.run_map(rows+rows[:1], args))

    def test_controller(self):
        plan = bytearray(9*8)
        for dies in range(1, 5):
            for maximum in (32, 64, 896, 4096):
                for lines in (1, 31, maximum-1, maximum):
                    packed = 4*maximum + 5*(maximum//8)
                    cap, limit = ((dies-1) << 24) | lines, 4 << 24 | maximum
                    n = self.api.call("controller", aic3(), cap, limit, plan)
                    self.assertEqual(n, dies*lines)
                    self.assertEqual(plan, words([0x40000, 0x38000, dies, lines, maximum,
                                                  0x10000, packed, packed, packed]))
        saved = bytes(plan)
        for packet in (aic3()[:-1], aic3(event=0), aic3(event=0x100fc),
                       aic3(event=0x10110), aic3(event=0x10118),
                       aic3((4, 0, 0)), aic3((0, 8, 0)), aic3((0, 0, 8)),
                       aic3((0x40000, 0, 0)), aic3((0, 0x6010, 0x6008))):
            self.assertFalse(self.api.call("controller", packet, 0x1000021, 0x2000040, plan))
            self.assertEqual(plan, saved)
        for cap, limit in ((0, 0x1000040), (0x1000021, 0x1000040),
                           (0x4000021, 0x5000040), (65, 0x1000040),
                           (1, 0x100003f), (1, 0x1001020),
                           (1 << 32 | 1, 0x1000040), (1, 1 << 32 | 0x1000040)):
            self.assertFalse(self.api.call("controller", aic3(), cap, limit, plan))
            self.assertEqual(plan, saved)

    def test_irq(self):
        # Compare the native export with independent per-line ownership
        # and generation counters, across die and 32-bit register boundaries.
        plan = bytearray(72)
        lines = 67
        mask, clear = 0x6100, 0x6200
        n = self.api.call("controller", aic3((0x6000, mask, clear)),
                          0x3000000 | lines, 0x4000080, plan)
        self.assertEqual(n, 4*lines)
        plan = bytes(plan)
        slots = bytearray(24*n)
        owners = [0]*n
        tokens = [0]*n
        busy = [False]*n
        rng = random.Random(0xa1c3)
        for _ in range(4096):
            i = rng.randrange(n)
            die, number = divmod(i, lines)
            event = (die << 24) | 0x10000 | number
            op = rng.choice([1, 2, 2, 3, 3, 4, 5])
            actor = (owners[i] or rng.randrange(1, 8)) if op != 2 else 0
            token = tokens[i] if op in (3, 4) else 0
            if not rng.randrange(8):
                token ^= 1
            if not rng.randrange(8):
                actor ^= 8
            daif = rng.choice([0xc0]*8+[0, 0x40, 0x80])
            req = words([op, event, actor, token, daif])
            reply = bytearray(b"?"*32)
            actual = self.api.call("irq", plan, slots, req, reply)
            expected = 0
            if daif == 0xc0:
                if op == 1 and not owners[i] and actor and not token:
                    owners[i], tokens[i] = actor, tokens[i]+1
                    expected = 1
                elif op == 2 and not actor and not token and owners[i] and not busy[i]:
                    busy[i], tokens[i] = True, tokens[i]+1
                    expected = 2
                elif owners[i] == actor and actor and token == tokens[i]:
                    if op == 4 or (op == 3 and busy[i]):
                        busy[i] = False
                        if op == 4:
                            owners[i] = 0
                        expected = 1
            self.assertEqual(actual, expected)
            if expected == 1:
                start = 0x10200 + (32+mask*die if op == 4 else 48+clear*die)
                self.assertEqual(reply, words([start+(number//32)*4, 1 << (number % 32),
                                               actor, tokens[i]]))
            elif expected == 2:
                self.assertEqual(reply, words([0, 0, owners[i], tokens[i]]))
            else:
                self.assertEqual(reply, b"?"*32)
            self.assertEqual(slots[24*i:24*i+24], words([owners[i], tokens[i], busy[i]]))
        self.assertEqual(slots, b"".join(map(words, zip(owners, tokens, busy))))
        slots[:24] = words([7, (1 << 64)-1, 0])
        original = bytes(slots)
        for event in (0, 0x10000, 0x10000+lines, 0x4010000, 0x40001, 1 << 32 | 0x10000):
            req = words([2, event, 0, 0, 0xc0])
            self.assertFalse(self.api.call("irq", plan, slots, req, reply))
        self.assertEqual(slots, original)

    def test_receiving_side(self):
        record = BASE+PAGE
        kernel, length = DEFAULT[6:8]
        mmio = [(5*PAGE, PAGE, 3), (8*PAGE, 4*PAGE, 3)]
        cores = [0x100, BASE+42*PAGE+8, 0x101, BASE+42*PAGE+16]
        rows = mmio+[(record, 25232, 2), (BASE+42*PAGE, 32, 2)]
        raw = self.run_map(rows)
        header = words([0x324d344d54434f4e, len(raw), kernel, length,
                        *mmio[0][:2], *mmio[1][:2], 0x3ffc, 0, 2, *cores]).ljust(600, b"\0")
        data = header+words([2, 4, 12, 0x2000, 0, 0, 0])+raw

        def admit(packet, base=record, arena=BASE+32*PAGE):
            return self.api.call("admit", packet, base, kernel, length, arena, 8*PAGE)

        self.assertEqual(admit(data), (BASE+32*PAGE)//4096)
        self.assertEqual(admit(header+words([3, 0x10, 0x20, 0x2000, 0, 0, 0])+raw),
                         (BASE+32*PAGE)//4096)
        for i in (0, 1, 599, 600, 655, 656, len(data)-1):
            self.assertFalse(admit(data[:i]))
        for at, value in ((0, 0), (8, 24), (16, BASE), (24, 0), (32, kernel),
                          (40, PAGE+1), (48, 5*PAGE), (56, PAGE-1),
                          (64, PAGE), (64, 3), (80, 32), (88, 0),
                          (96, BASE+32*PAGE), (96, record+8), (96, kernel),
                          (104, cores[0]), (112, cores[1]), (0, 0x314d344d54434f4e),
                          (64, 4), (64, 12), (64, 0x2000), (600, 1), (608, 8),
                          (616, 4), (624, 0), (632, 9), (640, 1 << 40), (648, 3)):
            self.assertFalse(admit(data[:at]+words([value])+data[at+8:]), at)
        self.assertFalse(admit(data[:-1]+b"\x01"))
        extra = struct.pack("<QQIH2x", END, PAGE, 2, 14)
        self.assertFalse(admit(data[:8]+words([len(raw)+24])+data[16:]+extra))
        self.assertFalse(admit(data, base=kernel))
        self.assertFalse(admit(data, base=BASE+50*PAGE))
        self.assertFalse(admit(data, arena=BASE+35*PAGE))
        self.assertFalse(admit(data, arena=kernel))


if __name__ == "__main__":
    unittest.main(verbosity=2)

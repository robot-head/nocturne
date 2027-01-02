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
        cls.api = local_library.load("nucleus/apple", "apple", EXPORTS, ("nucleus/firmware",))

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

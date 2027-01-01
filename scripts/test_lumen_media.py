"""Compare Vesper's horizontal glyph acceptance with a scalar reference."""
import random
from struct import pack
import unittest

from lumen_media import reader


def reference(rows, count):
    # The five characters of Aβô𐍈p have these UTF-8 start offsets.
    offsets = [r[1] for r in rows]
    if not offsets or min(offsets) != 0:
        return 0
    if offsets == sorted(offsets):
        order = 1
    elif offsets == sorted(offsets, reverse=True):
        order = 3
    else:
        return 0
    width = 0
    for index, start, dx, dy, x, y in rows:
        if index >= count or start not in (0, 1, 3, 5, 9) or dx > 32768 or dy:
            return 0
        if not all(value <= 32768 or value >= 2**32-32768 for value in (x, y)):
            return 0
        width += dx
    return order << 32 | width


class Horizontal(unittest.TestCase):
    def test_reference(self):
        randomizer = random.Random(891070)
        obj = reader()
        text = "Aβô𐍈p".encode()
        for _ in range(1024):
            count = randomizer.randint(1, 1200)
            rows = [[randomizer.randrange(count), offset, randomizer.randrange(100), 0,
                     randomizer.randrange(-100, 101) % 2**32, randomizer.randrange(-100, 101) % 2**32]
                    for offset in (0, 1, 3, 5, 9)]
            if randomizer.getrandbits(1):
                rows.reverse()
            if randomizer.getrandbits(1):
                randomizer.choice(rows)[randomizer.randrange(6)] = randomizer.randrange(1 << 32)
            packet = b"".join(pack("<6I", *row) for row in rows)
            self.assertEqual(obj.call("glyphs", packet, text, count), reference(rows, count), rows)

    def test_limits(self):
        glyphs = reader().call
        row = pack("<6I", 7, 0, 32768, 0, 32768, 2**32-32768)
        self.assertEqual(glyphs("glyphs", row*16384, b"z", 8), 1 << 32 | 32768*16384)
        for packet, text, count in ((row*16385, b"z", 8), (row, b"z"*65537, 8),
                                    (row, b"", 8), (b"", b"z", 8), (row, b"z", 65537)):
            self.assertEqual(glyphs("glyphs", packet, text, count), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

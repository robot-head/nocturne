import random
import unittest

from glass_spine import window


class VirtualList(unittest.TestCase):
    def test_fold(self):
        rng = random.Random(777)
        for _ in range(1200):
            total = rng.randrange(50000)
            top, size = rng.randrange(total+1), rng.randrange(160)
            first, last = sorted(rng.choices(range(total+1), k=2))
            actual = window(total, top, size, fold=(first, last))
            left = tuple(range(top, min(first, top+size)))
            start = max(top, last)
            self.assertEqual(actual, left+tuple(range(start, min(total, start+size-len(left)))))

    def test_bounds(self):
        end = (1 << 64)-1
        self.assertEqual(window(end, end-4096, 4096), tuple(range(end-4096, end)))
        self.assertEqual(window(end, 3, 4096, fold=(3, end-1)), (end-1,))
        self.assertEqual(window(end, 9, 0), ())
        for dims in ((20, -1, 2), (20, 21, 3), (0, 0, 4097), (end+1, 5, 1)):
            with self.assertRaises(ValueError):
                window(*dims)


if __name__ == "__main__":
    unittest.main(verbosity=2)

from concurrent.futures import ThreadPoolExecutor
import random
import unittest

import glass_scan
from glass_tiles import visible


class Tiles(unittest.TestCase):
    def test_geometry(self):
        rng = random.Random(0xB278)
        for count in (0, 1, 3, 15, 16, 17, 31, 32, 33, 64, 451, 8192):
            candidates, expected = [], []
            for i in range(count):
                x, y = rng.randrange(-1000, 2000)*256, rng.randrange(-50, 200)*256
                r, b = x+rng.randrange(1, 102400), y+rng.randrange(1, 10240)
                start, end = i*2, i*2+2
                candidates.append((x, y, r, b, start, end, 255))
                if x < 1200*256 and y < 120*256 and r > 0 and b > 0:
                    expected.append((start, end))
            self.assertEqual(visible(candidates, 1200, 120), expected)

    def test_scopes(self):
        def batch(n):
            rows = [(0 if i % 3 else -256, 0, 256 if i % 3 else 0, 256, i, i+1, 42)
                    for i in range(n)]
            expected = [(i, i+1) for i in range(n) if i % 3]
            self.assertEqual(visible(rows, 1, 1), expected)
            rows[n//2] = rows[n//2-1]
            with self.assertRaises(ValueError):
                visible(rows, 1, 1)

        with ThreadPoolExecutor(max_workers=3) as executor:
            list(executor.map(batch, (240, 241, 255, 256, 257, 480, 8191, 16384)))
        glass_scan.close()
        batch(450)

    def test_edges(self):
        rows = [(-1, 0, 0, 2, 0, 1, 0), (0, -1, 1, 1, 1, 2, 0),
                (256, 1, 257, 2, 2, 5, 0), (255, 0, 258, 2, 5, 9, 0)]
        self.assertEqual(visible(rows, 1, 1), [(1, 2), (5, 9)])
        for bad in ([rows[2], rows[1]], [rows[1]]*2, [(2, 0, 1, 1, 0, 1, 0)],
                    [(0, 0, 1, 1 << 31, 0, 1, 0)], [(0, 0, 1, 1, 0, 16385, 0)]):
            with self.assertRaises(ValueError):
                visible(bad, 1, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

import unittest

from glass_clock import Clock


class Cadence(unittest.TestCase):
    def test_boundaries(self):
        now = 9
        clock = Clock(lambda: now)
        for i in (*range(1, 300), 100_000, 120_000_000, 2_000_000_000_000):
            now = 9+i*1_000_000_000//120-1
            self.assertEqual(clock.engine.call("elapsed", now-9), i-1)
            now += 1
            self.assertEqual(clock.until_next(), 0)
            self.assertEqual(clock.advance(4, 15), 14 if i < 300 else 0)
            self.assertIsNone(clock.advance(4, 15))
            self.assertEqual(clock.tick, i)
        self.assertEqual(clock.missed, clock.tick-302)


if __name__ == "__main__":
    unittest.main(verbosity=2)

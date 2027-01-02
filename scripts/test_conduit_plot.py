"""Full-range numeric plots and direct publication into sealed data pages."""
import mmap
import random
import unittest

from conduit import DataLane, MAX_BYTES, PATHS, TEXT, data_engine
from conduit_plot import BINS, SAMPLES, Extent, brush, draw


def expected(values, k):
    low, high = min(values), max(values)

    def point(offset, extent):
        return 1024 + (63487*offset//extent if extent else 63487//2)

    def y(v):
        return 65535-point(v-low, high-low)

    def path(op, rgba, *corners):
        return (op, *bytes.fromhex(rgba), *corners)

    n = len(values)
    bars, lines, dots = [], [], []
    for i in range(k):
        segment = values[i*n//k:(i+1)*n//k]
        x, level = point(i, k-1), y(segment[-1])
        if n > k:
            half = 512 if k <= 32 else 63487//(k*3)
            bars.append(path(2, "0c6589ff", x-half, y(max(segment))-90, x+half, y(min(segment))+90))
        elif n <= 32:
            dots.append(path(3, "f2f7fbff", x-320, level-768, x+320, level+768))
        if i:
            lines.append(path(1, "40d7dcff", last[0], last[1], x, level))
        last = x, level
    return bars+lines+dots


class Plot(unittest.TestCase):
    def test_brush(self):
        rng = random.Random(4178)
        for low, high in [(0, 2**64-1), (0, 1), (17, 17), (2**64-250, 2**64-1), (2, 80000)]:
            for _ in range(240):
                a, b = sorted((rng.randrange(65536), rng.randrange(65536)))
                span = high-low
                projected = brush(low, high, a, b)
                if span:
                    lo = low+max(0, ((64511-b)*span+63486)//63487)
                    hi = low+min(span, ((64512-a)*span+63486)//63487-1)
                    expected = (lo, hi) if lo <= hi else None
                else:
                    expected = (low, low) if a <= 32768 <= b else None
                self.assertEqual(projected, expected)
                if projected:
                    for x in (*projected, projected[0]-1, projected[1]+1):
                        if low <= x <= high:
                            y = 64511-63487*(x-low)//span if span else 32768
                            self.assertEqual(a <= y <= b, projected[0] <= x <= projected[1])

    def test_scales(self):
        rng = random.Random(7402)
        edge = (2**64-1)//63487
        cases = [([0, edge, edge+1, 2**63-1, 2**64-2, 2**64-1], BINS),
                 ([2**64-1]*97, 45), ([42], 1), ([0, 1], 1), ([0, 1], 2),
                 ([42, 77, 11, 42]*32768, BINS)]
        for size in (3, 31, 32, 33, 159, 160, 161, 997):
            for budget in (1, 33, BINS):
                cases.append(([rng.getrandbits(64) for _ in range(size)], budget))
                cases.append(([rng.randint(2**64-1000, 2**64-1) for _ in range(size)], budget))
        with DataLane(1) as lane:
            for i, (values, budget) in enumerate(cases):
                with self.subTest(n=len(values), budget=budget):
                    k = min(len(values), budget)
                    extent = draw(lane, iter(values), budget)
                    self.assertEqual(extent, Extent(len(values), k, min(values), max(values)))
                    with lane.receive() as frame:
                        self.assertEqual(frame.sequence, i+1)
                        self.assertTrue(frame.data.readonly)
                        self.assertEqual(frame.descriptor.kind, PATHS)
                        self.assertEqual(frame.descriptor.size, frame.descriptor.rows*24)
                        self.assertEqual(list(frame.paths()), expected(values, k))

    def test_limits(self):
        with DataLane(1) as lane:
            for values in ([], [True], [0, -1], [1, "2"], [2**64], range(SAMPLES+1)):
                self.assertRaises(ValueError, draw, lane, values)
            for budget in (True, 0, BINS+1, 1.0):
                self.assertRaises(ValueError, draw, lane, [1], budget)
            draw(lane, [1])
            self.assertRaises(BlockingIOError, draw, lane, [3])
            with lane.receive() as frame:
                self.assertEqual(frame.sequence, 1)
                self.assertEqual(list(frame.paths()), expected([1], 1))

    def test_private_writer(self):
        held = []

        def write(page):
            self.assertIsInstance(page, mmap.mmap)
            held.append(page)
            page[:5] = b"night"
            return 0, 5

        def interrupted(page):
            write(page)
            raise InterruptedError

        with DataLane(1) as lane:
            for bad in (-1, 0, MAX_BYTES+1, True):
                self.assertRaises(ValueError, lane.produce, TEXT, bad, write)
            self.assertFalse(held)
            for result in ((0, 9), (1, 1), (0, -1), (-1, 0), (2**32, 0), (0, True)):
                self.assertRaises(ValueError, lane.produce, TEXT, 8, lambda _: result)
            self.assertRaises(InterruptedError, lane.produce, TEXT, 8, interrupted)
            self.assertTrue(held[-1].closed)
            self.assertRaises(ValueError, lane.produce, PATHS, 8, write)
            self.assertTrue(held[-1].closed)
            self.assertEqual(lane.produce(TEXT, 8, write), 1)
            self.assertTrue(held[-1].closed)
            with lane.receive() as frame:
                self.assertEqual(bytes(frame.data), b"night")
                self.assertRaises(TypeError, frame.data.__setitem__, 0, 12)
                with self.assertRaises(BufferError):
                    data_engine().call("quarantine", b"xx", frame.data.obj, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

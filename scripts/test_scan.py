import random
import unittest

from prism_columns import MAX
from prism_scan import CliDiag, METRICS, locate, matches, metric_pages, scan, ordered


class Scanner(unittest.TestCase):
    def test_reference(self):
        rng = random.Random(193)
        for n in (0, 1, 15, 16, 31, 32, 63, 64, 65, 127, 128, 129, 1024):
            raw = bytes(rng.randrange(4) for _ in range(n))
            for p in (b"\0", b"\3", b"\1\2", b"\3\2\0", raw[-80:] or b"unknown"):
                expected = [i for i in range(n) if raw.startswith(p, i)]
                self.assertEqual(list(locate(raw, p)), expected)
                self.assertEqual(list(locate(raw, p, threads=3, window=11)), expected)

    def test_overlap(self):
        raw = b"ab"*65540
        self.assertEqual(list(locate(raw, b"ababa", threads=4)), list(range(0, len(raw)-4, 2)))
        self.assertEqual(list(locate(bytes(4182), bytes(4096), threads=4, window=254)),
                         list(range(87)))
        for pattern in (b"", b"a"*4097):
            with self.assertRaises(ValueError):
                list(locate(raw, pattern))

    def test_lines(self):
        raw = b"a\r\nb\n\nccc"
        self.assertEqual([(r["offset"], r["length"]) for r in matches(raw)],
                         [(0, 1), (3, 1), (5, 0), (6, 3)])
        self.assertEqual([r["line"] for r in matches(raw, b"\n")], [1, 2, 3])
        self.assertEqual([r["line"] for r in matches(raw, b"cc")], [4, 4])
        self.assertEqual(sum(map(len, scan(b"x"*80000, dict(arg_needle="x")))), 80000)

    def test_metrics(self):
        data = [f"{i},2,{i*4},200,{MAX},0" for i in range(20000)]
        pages = list(metric_pages("\r\n".join(data).encode(), threads=4))
        self.assertGreater(len(pages), 1)
        self.assertEqual(sum(map(len, pages)), len(data))
        rows = [r for page in pages for r in page.where("timestamp_us", "ge", 19995).rows()]
        self.assertEqual([r["timestamp_us"] for r in rows], list(range(19995, 20000)))
        self.assertEqual(rows[-1], dict(zip(METRICS.names, (19999, 2, 79996, 200, MAX, 0))))
        first = b"1,2,3,4,5,6\n"
        for bad, pos in ((b"1,X", 2), (b"9,0,1", 5), (b"1,2,3,4,5,6,7", 11),
                         (b"1,2,3,4,5,6\r", 12), (f"{MAX+1},0,0,0,0,0".encode(), 19)):
            with self.assertRaises(CliDiag) as e:
                list(metric_pages(first+bad))
            self.assertEqual(e.exception.at, len(first)+pos)

    def test_cancellation(self):
        touched = []
        def checkpoint():
            if len(touched) == 4:
                raise TimeoutError()
            touched.append(True)
        with self.assertRaises(TimeoutError):
            list(ordered(lambda n: n, ((x,) for x in range(1000)), 3, checkpoint))
        self.assertEqual(len(touched), 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)

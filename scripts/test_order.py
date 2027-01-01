from contextlib import ExitStack
import random
import struct
import tempfile
import unittest

from prism_columns import Batch, Layout, MAX
import prism_order as sort


class Order(unittest.TestCase):
    layout = Layout(("sequence", "key", "name"), frozenset({"name"}))

    def setUp(self):
        rng = random.Random(491)
        self.rows = [dict(sequence=i, key=rng.choice((0, 1, 2, 3, 1 << 63, MAX)),
                          name=f"service-π-{i % 17}") for i in range(1001)]
        self.input = [Batch.from_rows(self.layout, self.rows[i:i+100]) for i in range(0, 1001, 100)]

    def test_spill_order(self):
        for reverse in (False, True):
            for run in (131072, 67):
                actual = sort.order(self.layout, self.input, "key", reverse=reverse,
                                    run_size=run, fan_in=3, page=14)
                expected = sorted(self.rows, key=lambda r: r["key"], reverse=reverse)
                self.assertEqual([r for b in actual for r in b.rows()], expected)

    def test_projection_and_limits(self):
        pages = [b.where("sequence", "lt", 90).project(("key", "sequence")) for b in self.input]
        layout = pages[0].layout
        for args in [dict(limit=7), dict(limit=12, tail=True), dict(limit=13, by="key"),
                     dict(limit=24, by="key", tail=True)]:
            actual = [r["sequence"] for b in sort.top(layout, pages, args) for r in b.rows()]
            values = self.rows[:90]
            if "by" in args:
                values = sorted(values, key=lambda r: r["key"], reverse=not args.get("tail"))
            elif args.get("tail"):
                values = values[-args["limit"]:]
            self.assertEqual(actual, [r["sequence"] for r in values[:args["limit"]]])

    def test_retention(self):
        before = sort.ROW_CACHE
        self.addCleanup(setattr, sort, "ROW_CACHE", before)
        sort.ROW_CACHE = 4800
        with ExitStack() as stack:
            p = sort.Pages(self.layout, stack)
            for b in self.input:
                p.append(b)
            self.assertIsNotNone(p.file)
            for n in (1000, 0, 50, 99, 105, 985, 41):
                page, row = divmod(n, 100)
                self.assertEqual(p.row((page << sort.ROW_BITS)+row), self.rows[n])
            self.assertLessEqual(p.size, sort.ROW_CACHE)
        self.assertTrue(p.file.closed)

    def test_guards(self):
        with tempfile.TemporaryFile() as f:
            with self.assertRaises(ValueError):
                list(sort.tournament(f, [sort.Run(0, 16, False)], True, 16, None))
        data = struct.pack("<6Q", 2, 1, 7, 0, 3, 1)
        self.assertEqual(sort.engine().call("compete", data, 2, 0, bytearray(16)), 0)
        self.assertEqual(sort.engine().call("compete", data, 2, 1, bytearray(16)), 0)
        self.assertEqual(sort.engine().call("sort", bytearray(8), 0), 0)
        self.assertEqual(list(sort.order(self.layout, [], "key")), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)

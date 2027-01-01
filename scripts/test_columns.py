import operator
import random
import struct
import unittest

import conduit
from prism_columns import Batch, Layout, MAX, OPS, engine, full


class Columns(unittest.TestCase):
    def test_partial_tiles(self):
        rng = random.Random(1819)
        layout = Layout(("latency_us", "status_code", "service"), frozenset({"service"}))
        for n in (*range(35), 255, 257, 1024):
            rows = [dict(latency_us=rng.randrange(MAX+1), status_code=rng.randrange(600),
                         service=f"service-{i%7}") for i in range(n)]
            batch = Batch.from_rows(layout, rows)
            self.assertEqual(list(batch.rows()), rows)
            for op in OPS:
                test = getattr(operator, op)
                for threshold in (0, 1 << 63, MAX):
                    selected = batch.where("latency_us", op, threshold).where("status_code", "ge", 300)
                    projected = selected.project(("service", "latency_us"))
                    self.assertIs(projected.data, batch.data)
                    expected = [row for row in rows if test(row["latency_us"], threshold)
                                and row["status_code"] >= 300]
                    self.assertEqual(list(selected.rows()), expected)
                    self.assertEqual(projected.summary("latency_us"),
                                     (len(expected), min(MAX, sum(r["latency_us"] for r in expected))))
                    self.assertEqual(len(selected), len(expected))
                    with self.assertRaises(ValueError):
                        projected.summary("status_code")
                    with self.assertRaises(ValueError):
                        projected.where("service", "eq", 0)

    def test_sealed_columns(self):
        layout = Layout(("inode", "size"))
        data = Batch.from_rows(layout, [dict(inode=i, size=i*2) for i in range(47)])
        with conduit.DataLane() as lane:
            lane.post(conduit.TABLE, data.data, data.count, schema=layout.schema)
            with lane.receive() as frame:
                other = Layout(("size", "inode"))
                with self.assertRaises(ValueError):
                    Batch.borrow(other, frame)
                selected = Batch.borrow(layout, frame).where("inode", "gt", 20)
                self.assertIs(selected.data, frame.data)
                self.assertEqual(selected.summary("size"), (26, 1742))
            with self.assertRaises(ValueError):
                selected.summary("size")

    def test_bounds(self):
        core = engine()
        bad = memoryview(bytes(17))[1:]
        for data in (bad, b"abc", bytearray(8)):
            with self.assertRaises(ValueError):
                core.call("select", data, 0, 1, 1, 0)
        data = struct.pack("<16Q", *range(16))
        for start, n in ((0, 17), (1, 16), (MAX, 1)):
            self.assertEqual(core.call("select", data, start, n, 1, 0), 65536)
        shared = bytearray(16)
        with self.assertRaisesRegex(ValueError, "overlapping mutable"):
            core.call("aggregate", memoryview(shared).toreadonly(), 0, 0, full(0), shared)
        self.assertEqual(core.call("filter", data, 16, 0, 1, 0, 1, shared), MAX)
        self.assertEqual(shared, bytes(16))


if __name__ == "__main__":
    unittest.main(verbosity=2)

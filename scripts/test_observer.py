from concurrent.futures import ThreadPoolExecutor
import json
import struct
import unittest

from prism_monitor import engine, meter, Ring, ROW, TASK, MAX
from prism_schema import CliDiag
from test_identity import invoke
from vesh_runtime import Runtime
from wallet import Right, Wallet


class Monitor(unittest.TestCase):
    def test_linear_ring(self):
        ring = Ring(4242)
        with ThreadPoolExecutor(6) as workers:
            writes = list(workers.map(lambda x: ring.publish(x, "vscan", x, 3, 0), range(480)))
        self.assertEqual(sorted(writes), list(range(1, 481)))
        recent = list(ring.read())
        self.assertEqual([r["sequence"] for r in recent], list(range(225, 481)))
        self.assertEqual(list(ring.read(229, 8)), recent[5:13])
        self.assertEqual(list(ring.read(480)), [])
        for row in recent:
            self.assertEqual(row["job"], row["start_ns"])
            self.assertEqual(row["stage"], "vscan")
            self.assertEqual(row["outcome"], "ok")
        self.assertEqual(engine().call("collect", bytes(ring.words), 4243, 0, 8, bytearray(384)), 0)
        corrupt = ring.words.copy()
        struct.pack_into("<Q", corrupt, 16, 0)
        ring.words = corrupt
        with self.assertRaises(CliDiag):
            list(ring.read())

    def test_task_privacy(self):
        rows = TASK.pack(100, 720, 1, 0, 0, 0, 0)+TASK.pack(101, 2, 4, 3, 21, 4096, 1024)
        dst = bytearray(48)
        self.assertEqual(engine().call("tasks", rows, 101, 1, dst), 1)
        self.assertEqual(engine().call("tasks", rows, 101, 0, dst), 2)
        self.assertEqual(ROW.unpack(dst), (2, 4, 3, 21, 4096, 1024))
        self.assertEqual(engine().call("tasks", rows, 100, 0, bytearray(40)), 0)
        for a in (0, 1, 2, 1042, MAX):
            for b in (0, 1, 7, MAX):
                self.assertEqual(meter().call("trend", a, b), (a+b)//2)

    def test_grants(self):
        denied = (("ps-cap",), ("pulse-top",), ("trace-span",))
        for command in denied:
            self.assertEqual(invoke("prism", *command, status=2), b"")
        row = json.loads(invoke("prism", "--sys", "ps-cap"))
        self.assertEqual((row["job"], row["state"]), (0, "running"))
        self.assertGreater(row["fuel"], 0)
        self.assertEqual(invoke("vesh", "--sys", "-c", "ps-cap", status=2), b"")
        self.assertEqual(invoke("vesh", "--sys", "-c", "trace-span [@trace=ring]", status=2), b"")

    def test_host_trace(self):
        output = []
        with Runtime(Wallet(Right.TRACE | Right.SYSSTAT), lambda s: output.append(s.as_bytes()),
                     stdin=lambda: b"cat and mouse") as shell:
            shell.run('spawn job = vscan "private-pattern" within 15s; await_job job')
            shell.run("ps-cap [@sys=supervisor]")
            rows = list(map(json.loads, output[-1].splitlines()))
            self.assertEqual({r["job"] for r in rows}, {0, 1})
            self.assertEqual(rows[1]["state"], "completed")
            shell.run("pulse-top [@sys=supervisor] --samples=3")
            rows = list(map(json.loads, output[-1].splitlines()))
            self.assertEqual([r["sample"] for r in rows], [1, 2, 3])
            self.assertTrue(all(r["trend"] <= r["fuel"] for r in rows))
            with self.assertRaises(CliDiag):
                shell.run("vscan --metrics")
            shell.run("trace-span [@trace=ring]")
            rows = list(map(json.loads, output[-1].splitlines()))
            self.assertNotIn(b"private-pattern", output[-1])
            self.assertTrue(any(r["stage"] == "vscan.batch" and r["job"] == 1 for r in rows))
            self.assertTrue(any(r["stage"] == "vscan.batch" and r["outcome"] == "failed" for r in rows))
            shell.run("trace-span [@trace=ring] --since=1 --limit=1")
            self.assertEqual(json.loads(output[-1])["sequence"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)

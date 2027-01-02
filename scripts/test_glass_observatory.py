import math
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from glass_desktop import Desktop, OBSERVATORY
from glass_observatory import Observatory
from observatory import SAMPLE, Sampler, engine, summarize
from prism_monitor import SIZE
from test_glass_desktop import options
from vesh_runtime import Runtime
from wallet import Right, Wallet


class Telescope(unittest.TestCase):
    def scope(self, mask):
        shell = self.enterContext(Runtime(Wallet(mask), lambda s: s.as_bytes(),
                                          stdin=lambda: b"event"))
        app = Observatory(Sampler(SimpleNamespace(runtime=shell, busy=False)))
        app.open()
        return shell, app

    def test_native(self):
        first = [dict(job=n, fuel=5+n, stack=1, escrow=30, cache=9) for n in range(1024)]
        state = summarize(first, {})
        rows = [dict(row, fuel=row["fuel"]+row["job"]) for row in reversed(first)]
        summarize(rows, state)
        for row in rows:
            self.assertEqual(row["samples"], 2)
            self.assertEqual(row["trend"], row["job"]//2)
        counter = bytes(32)
        for data, size in ((counter, 40), (counter[:-8], 48), (counter*1025, 1025*SAMPLE.size)):
            result = bytearray(b"x"*size)
            self.assertEqual(engine().call("refresh", data, result), 0)
            self.assertEqual(result, b"x"*size)

    def test_independent_grants(self):
        for mask in (Right(0), Right.SYSSTAT, Right.TRACE, Right.SYSSTAT | Right.TRACE):
            shell, app = self.scope(mask)
            shell.run('spawn j = vscan "sensitive" within 8s; await_job j')
            app.open()
            self.assertEqual(bool(app.tasks), bool(mask & Right.SYSSTAT))
            self.assertEqual(bool(app.spans), bool(mask & Right.TRACE))
            self.assertNotIn("sensitive", str((app.tasks, app.spans)))
            self.assertFalse(app.has_selection())
            if mask & Right.SYSSTAT:
                self.assertEqual([t["state"] for t in app.tasks], ["idle", "completed"])
                self.assertEqual(app.tasks[0]["samples"], 1)
            if mask == Right.TRACE:
                with patch.object(shell.observer, "_snapshot", side_effect=AssertionError):
                    app.open()
            if not mask:
                self.assertEqual(app.badge(), "[sys:none]")

    def test_revocation_during_pause(self):
        shell, app = self.scope(Right.TRACE | Right.SYSSTAT | Right.ADMIN)
        shell.run('spawn j = vscan "data" within 8s; await_job j')
        app.open()
        app.key("down")
        app.key("return")
        self.assertEqual(app.job, 1)
        self.assertTrue(app.items())
        self.assertTrue(all(item["job"] == 1 for item in app.items()))
        app.key(" ")
        shell.run("cap [@admin=wallet] --rights=0")
        app.version()
        self.assertFalse(app.job or app.tasks or app.spans or app.sampler._history)
        self.assertFalse(app.paused)
        self.assertEqual(app.badge(), "[sys:none]")

    def test_limited_ring(self):
        shell, app = self.scope(Right.TRACE)
        ring = shell.observer.ring
        ring.publish(8, "vscan", 1, 6, 0)
        app.open()
        app.key(" ")
        for i in range(1, SIZE+1):
            ring.publish(42, "vscan.batch", i, 0, 1)
        app.open()
        self.assertEqual(len(app.spans), 1)
        app.key(" ")
        app.poll()
        self.assertEqual(len(app.spans), SIZE)
        self.assertEqual(app.spans[-1]["sequence"], 2)
        self.assertTrue(all(span["job"] == 42 for span in app.spans))
        ring.words[16:24] = bytes(8)
        app.open()
        self.assertTrue(app.error)
        self.assertFalse(app.spans)

    def test_session(self):
        args = options()
        args.sys = args.trace = True
        args.app = "observatory"
        d = self.enterContext(Desktop(args, 1120, 760))
        app = d.apps[OBSERVATORY]
        for i in range(5):
            d.console.runtime.run('spawn j = vscan "project" within 8s; await_job j')
        app.open()
        d.scene().finish()
        cx, cy, radius, n = app.graph
        angle = math.tau*2.5/n-math.pi/2
        app.pointer("down", cx+radius*math.cos(angle), cy+radius*math.sin(angle))
        self.assertEqual(app.row, 2)
        d.scene().finish()
        app.pointer("down", cx, cy)
        self.assertEqual(app.job, 2)
        self.assertTrue(all(r["job"] == 2 for r in app.items()))
        d.key("escape")
        self.assertFalse(app.trace)
        d.key("tab")
        d.resize(640, 440)
        d.key("end")
        d.scene().finish()
        self.assertIsNone(app.graph)
        self.assertGreater(app.top, 0)
        d.key("f12")
        self.assertTrue(d.desk.seat.xray)
        d.scene().finish()
        d.key("f12")
        d.desk.hide(OBSERVATORY, close=True)
        d.tick()
        self.assertFalse(app.active or app.tasks or app.spans)


if __name__ == "__main__":
    unittest.main(verbosity=2)

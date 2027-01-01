"""Conduit control receipts, checkpoints, deadlines and Vesh layer cleanup."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic_ns
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from conduit import Operation
from glass_console import ConsoleApp
from glass_manager import Rect
from glass_render import Scene
from glass_terminal import Console
from oxbow import Volume, format_volume
from vesh_runtime import JobControl, Stopped, Task
from wallet import DIRECTORY, Wallet


class Input:
    """Model a read which must finish before Vesh reaches another checkpoint."""

    def __init__(self):
        self.started = Event()
        self.ready = Event()
        self.read = Event()

    def read_for(self, check):
        self.started.set()
        if not self.ready.wait(15):
            raise AssertionError("input was never released")
        check()
        self.read.set()
        return b"night night"


class Jobs(unittest.TestCase):
    def command(self, line, wallet=None):
        term = self.enterContext(Console(wallet or Wallet(), SimpleNamespace(store=None, vault=None),
                                         greet=False))
        self.app = ConsoleApp(term)
        source = Input()
        term.runtime._input = source
        self.addCleanup(source.ready.set)
        self.assertFalse(term.suspend())
        term.insert(line)
        term.submit()
        self.assertTrue(source.started.wait(20), term.tape.snapshot()[1])
        return term, source

    def hold(self, term, source):
        self.assertTrue(self.app.key("z", True, False))
        self.assertTrue(term.control.paused)
        self.assertEqual(term.session.flags, 1)
        source.ready.set()
        group = term.control
        with group.changed:
            self.assertTrue(group.changed.wait_for(lambda: group.waiting > 0, timeout=5))
        self.assertFalse(term.future.done())
        self.assertFalse(source.read.is_set())

    def finish(self, term, status):
        self.assertEqual(term.future.result(timeout=20), status)
        self.assertEqual(term.poll(), status)
        self.assertFalse(term.control.paused)
        self.assertEqual(term.session.flags, 0)
        self.assertFalse(term.runtime.jobs)

    def test_resume(self):
        t, s = self.command("vscan night |>> vrel --count")
        self.hold(t, s)
        self.assertTrue(self.app.poll())
        scene = Scene(610, 340)
        self.app.paint(scene, Rect(0, 0, 610, 340), True, True)
        self.assertIn(b"Paused   Ctrl+Z  Resume", scene.finish().packet)
        before = t.session.sequence
        t.resize(78, 20)
        self.assertEqual((t.session.flags, t.session.dimensions), (1, (78, 20)))
        self.assertTrue(self.app.key("z", True, False))
        self.assertEqual(t.session.sequence, before+2)
        self.finish(t, 0)
        self.assertTrue(s.read.is_set())
        self.assertEqual(t.table.value(0, 0), 2)
        self.assertFalse(t.suspend())

    def test_pause_needs_receipt(self):
        t, s = self.command("vscan night")
        with patch.object(t.session, "request", side_effect=ValueError("no receipt")):
            self.assertRaises(ValueError, t.suspend)
        self.assertFalse(t.control.paused)
        s.ready.set()
        self.finish(t, 0)

    def test_interrupt_await(self):
        t, s = self.command("spawn scan = vscan night within 60s; await_job scan")
        self.hold(t, s)
        old = t.session
        close = t._close_session

        def after_worker():
            # Force the cancellation diagnostic to arrive before session
            # retirement, independently of host thread scheduling.
            self.assertEqual(t.future.result(timeout=20), 2)
            close()

        with patch.object(t, "_close_session", side_effect=after_worker):
            self.app.key("c", True, False)
        self.finish(t, 2)
        self.assertFalse(s.read.is_set())
        self.assertEqual(old.flags, 8)
        self.assertIsNone(t.table)
        self.assertEqual(t.tape.snapshot()[1][-2].text, "^C")
        self.assertIn("E_CANCEL", t.tape.snapshot()[1][-1].text)
        t.insert("vscan night")
        t.submit()
        self.finish(t, 0)
        self.assertEqual(t.table.count, 2)

    def test_interrupt_rolls_back(self):
        tmp = self.enterContext(TemporaryDirectory())
        path = Path(tmp)/"disk"
        format_volume(path, blocks=96)
        volume = self.enterContext(Volume(path))
        volume.mkdir("project")
        wallet = Wallet.attach(volume, "project", DIRECTORY)
        wallet.write("note", b"evening")
        initial = volume.generation
        t, s = self.command("try { unlink [@cwd=cwd] note; vscan night }", wallet)
        self.hold(t, s)
        self.assertEqual(wallet.read("note"), b"evening")
        t.interrupt()
        self.finish(t, 2)
        self.assertEqual(volume.generation, initial)
        self.assertEqual(wallet.read("note"), b"evening")
        self.assertFalse(volume._leases)
        self.assertFalse(t.runtime.layers)

    def test_close_paused(self):
        t, s = self.command("vscan night")
        self.hold(t, s)
        t.close()
        self.assertTrue(t.future.done())
        self.assertFalse(s.read.is_set())
        self.assertEqual(t.session.flags, 8)

    def test_deadline_while_paused(self):
        group = JobControl()
        group.pause(True)
        task = Task(1, deadline=monotonic_ns()+20_000_000, control=group)
        with self.assertRaises(Stopped) as e:
            task.check()
        self.assertEqual(e.exception.code, "E_TIMEOUT")
        self.assertTrue(group.paused)
        self.assertFalse(group.waiting)

    def test_adopt_or_retire(self):
        for retire in (True, False):
            group = JobControl()
            group.pause(True)
            task = Task(1, control=group)
            with ThreadPoolExecutor(1) as pool:
                try:
                    result = pool.submit(task.check)
                    with group.changed:
                        self.assertTrue(group.changed.wait_for(lambda: group.waiting == 1, timeout=5))
                    if retire:
                        task.cancel.set()
                    self.assertTrue(group.release(task, retiring=retire))
                    if retire:
                        self.assertRaises(Stopped, result.result, timeout=5)
                    else:
                        result.result(timeout=5)
                        group.interrupt()
                        task.check()
                        self.assertIsNone(task.control)
                finally:
                    group.interrupt()

    def test_no_adoption_after_attention(self):
        group = JobControl()
        task = Task(1, control=group)
        group.interrupt()
        self.assertFalse(group.release(task))
        self.assertRaises(Stopped, task.check)
        self.assertFalse(group.release(task))
        self.assertTrue(group.release(task, retiring=True))

    def test_racing_completion(self):
        t, s = self.command("vscan night")
        # Pretend a receipt reaches the UI just after the worker has
        # performed the final check. Poll must retire the pause as well.
        s.ready.set()
        t.future.result(timeout=20)
        t.session.request(Operation.SUSPEND)
        t.control.pause(True)
        self.finish(t, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

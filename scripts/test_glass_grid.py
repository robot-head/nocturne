"""Real Vesh, sealed pages, background Prism ordering and Vello grid commands."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from glass_console import ConsoleApp
from glass_grid import HEAD, ROW
from glass_manager import Rect
from glass_render import Scene
from glass_terminal import Console
from prism_columns import Batch, Layout
from prism_stream import Stream
from prism_schema import CliDiag
from wallet import Wallet


class Grids(unittest.TestCase):
    def setUp(self):
        self.term = self.enterContext(Console(Wallet(), SimpleNamespace(store=None, vault=None),
                                              greet=False))
        self.app = ConsoleApp(self.term)

    def submit(self, text, status=0):
        self.app.insert(text)
        self.app.key("return", False, False)
        self.assertEqual(self.term.poll(wait=True), status, self.term.tape.snapshot()[1][-1])
        self.app.poll()

    def display(self, w=460, h=244):
        scene = Scene(w, h)
        self.app.paint(scene, Rect(0, 0, w, h), True, True)
        self.assertGreater(scene.finish().submitted, 2)

    def key(self, key, ctrl=False):
        self.assertTrue(self.app.key(key, ctrl, False))

    def sort(self):
        self.key("return")
        if self.term.table.pending:
            self.term.table.pending[1].result(timeout=300)
            self.assertTrue(self.app.poll())

    def sample(self):
        fmt = Layout(("code", "path"), frozenset({"path"}))
        batches = [Batch.from_rows(fmt, [dict(code=n, path=s) for n, s in rows]) for rows in (
            [(7, "night"), (1, "star"), (5, "night")], [(3, "star"), (4, "dawn"), (5, "dawn")])]
        return Stream(fmt, batches)

    def load(self):
        self.term.terminal(self.sample())
        self.term.table = self.term.terminal.take()
        self.app.poll()
        return self.term.table

    def test_live(self):
        self.term.runtime._input = lambda: b"blue red blue\nblue\n"*40
        self.submit('vscan blue |>> vrel --project="offset,line"')
        self.display(330, 165)
        t = self.term.table
        self.assertEqual(t.layout.names, ("offset", "line"))
        self.assertEqual(t.count, 120)
        initial = t.pages[0].data
        self.assertTrue(initial.readonly)
        self.key("end")
        self.assertEqual(self.app.grid.row, 119)
        self.key("right")
        chosen = self.app.version()
        self.assertEqual(self.app.selection(chosen), "80")
        self.key("pageup")
        self.assertEqual(self.app.selection(chosen), "")
        self.assertLess(self.app.grid.row, 119)
        self.key("escape")
        self.display()
        self.assertFalse(self.app.grid.visible)
        self.key("g", True)
        self.assertTrue(self.app.grid.visible)
        self.submit("unknown", 2)
        self.assertTrue(t.closed)
        with self.assertRaises(ValueError):
            bytes(initial)
        self.assertIsNone(self.term.table)

    def test_global_order(self):
        t = self.load()
        pages = [bytes(p.data) for p in t.pages]
        for order in ((1, 3, 4, 2, 5, 0), (0, 2, 5, 4, 3, 1), tuple(range(6))):
            self.sort()
            self.assertEqual(tuple(t.order), order)
        self.key("right")
        self.sort()
        self.assertEqual(tuple(t.order), (4, 5, 0, 2, 1, 3))
        self.sort()
        self.assertEqual(tuple(t.order), (1, 3, 0, 2, 4, 5))
        self.assertEqual(pages, [bytes(p.data) for p in t.pages])
        self.assertEqual([t.value(i, 0) for i in range(6)], [1, 3, 7, 5, 4, 5])

    def test_pointer_and_size(self):
        t = self.load()
        self.display(240, 136)
        self.assertEqual(self.app.grid.cols, 1)
        self.key("right")
        self.assertEqual(self.app.grid.left, 1)
        self.display()
        self.assertEqual(self.app.grid.left, 0)
        _, x, stride = self.app.grid.geometry
        self.app.pointer("down", int(x+stride+10), HEAD+ROW+4)
        self.assertEqual(self.app.selection(self.app.version()), "star")
        self.app.pointer("down", int(x+20), HEAD-7)
        t.pending[1].result(timeout=300)
        self.app.poll()
        self.assertEqual(t.value(0, 0), 1)
        self.assertFalse(self.app.has_selection())
        self.app.scroll(3)
        self.assertEqual(self.app.grid.row, 3)
        self.app.pointer("down", 410, 17)
        self.assertFalse(self.app.grid.visible)
        self.key("l", True)
        self.assertTrue(t.closed)

    def test_limits_and_error(self):
        term = self.term.terminal
        for limit in ("MAX_BYTES", "MAX_ROWS", "MAX_PAGES"):
            with patch("glass_table."+limit, 1):
                term(self.sample())
            self.assertIsNone(term.table)
            self.assertIn("dawn", self.term.tape.snapshot()[1][-1].text)
        with patch.object(term.lane, "retain_table", side_effect=OSError()):
            term(self.sample())
        self.assertIsNone(term.table)
        self.assertIn("dawn", self.term.tape.snapshot()[1][-1].text)
        source = self.sample()
        with self.assertRaises(CliDiag) as er:
            term(Stream(source.layout, (source.data[0], source.data[1].project(("path",)))))
        self.assertEqual(er.exception.code, "E_SCHEMA")
        self.assertIsNone(term.table)
        term(self.sample())
        term(Stream.raw(b"plain"))
        self.assertIsNone(term.table)

    def test_retire_during_sort(self):
        table = self.load()
        view = table.pages[1].data
        work = self.enterContext(ThreadPoolExecutor(1))
        go, started = Event(), Event()

        def rank(*_):
            started.set()
            go.wait(5)
            self.assertTrue(view.readonly)
            return tuple(range(table.count))

        with patch.object(table, "_rank", side_effect=rank):
            self.assertTrue(table.sort(work, 0))
            self.assertTrue(started.wait(5))
            self.assertFalse(table.sort(work, 1))
            job = table.pending[1]
            table.close()
            with self.assertRaises(IndexError):
                table.value(0, 0)
            go.set()
            job.result(timeout=5)
            work.shutdown()
        with self.assertRaises(ValueError):
            bytes(view)

    def test_printable(self):
        layout = Layout(("event",), frozenset({"event"}))
        self.term.terminal(Stream.table(layout, [dict(event="a\nb\x1b\u202ec")]))
        self.term.table = self.term.terminal.take()
        self.display()
        self.key("home")
        self.assertEqual(self.app.selection(self.app.version()), "a�b��c")


if __name__ == "__main__":
    unittest.main(verbosity=2)

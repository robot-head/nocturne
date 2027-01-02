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

    def plot(self):
        self.key("p", True)
        table = self.term.table
        if table.pending:
            table.pending[1].result(timeout=300)
            self.assertTrue(self.app.poll())
        self.assertTrue(self.app.grid.plotting)
        self.assertIsNotNone(table.chart)
        return table.chart

    def test_plot_order(self):
        from glass_plot import render
        table = self.load()
        self.key("right")
        self.assertFalse(self.app.key("p", True, False))
        self.assertIsNone(table.pending)
        self.key("left")
        before = self.plot()
        self.assertEqual(before, render(0, [7, 1, 5, 3, 4, 5]))
        for w, h in ((180, 105), (210, 155), (460, 244), (900, 420)):
            self.display(w, h)
        self.key("end")
        self.assertEqual(self.app.selection(self.app.version()), "5")
        # The footer and cursor reflect the selected row, independently of
        # which axis tick happened to be painted last.
        scene = Scene(460, 244)
        with patch.object(scene, "label", wraps=scene.label) as labels:
            self.app.paint(scene, Rect(0, 0, 460, 244), True, True)
            self.assertEqual([call.args[2] for call in labels.call_args_list if call.args[1] == 231],
                             ["Row 6", "5"])
        self.assertGreater(scene.finish().submitted, 2)
        self.key("escape")
        self.assertTrue(self.app.grid.visible)
        self.assertFalse(self.app.grid.plotting)
        self.assertIs(self.plot(), before)
        self.key("p", True)
        self.sort()
        self.assertIsNone(table.chart)
        after = self.plot()
        self.assertNotEqual(before, after)
        self.assertEqual(after, render(0, [1, 3, 4, 5, 5, 7]))
        self.key("return")
        table.pending[1].result(timeout=300)
        self.app.poll()
        self.assertFalse(self.app.grid.plotting)
        self.assertEqual(self.plot(), render(0, [7, 5, 5, 4, 3, 1]))
        self.key("g", True)
        self.assertFalse(self.app.grid.visible)
        self.assertFalse(self.app.grid.plotting)
        self.key("g", True)
        self.assertFalse(self.app.grid.plotting)

    def test_dense(self):
        values = [2**64-1 if i == 41 else i for i in range(777)]
        self.term.terminal(Stream.table(Layout(("latency_us",)), [dict(latency_us=v) for v in values]))
        self.term.table = self.term.terminal.take()
        self.app.poll()
        chart = self.plot()
        self.assertEqual(chart.extent.high, 2**64-1)
        self.assertEqual(len(chart.marks), 319)
        self.display(760, 395)
        area = self.app.grid.plot_bounds
        field = area.field
        self.app.pointer("down", field.x, field.y)
        self.assertEqual(self.app.grid.row, 3)
        self.key("left")
        self.assertEqual(self.app.grid.row, 2)
        self.app.pointer("down", field.x+field.w-1, field.y)
        self.assertEqual(self.app.grid.row, 776)
        self.assertEqual(self.app.selection(self.app.version()), "776")
        self.app.pointer("down", 740, 16)
        self.assertFalse(self.app.grid.plotting)
        self.assertFalse(self.app.has_selection())
        self.assertIsNone(self.app.grid.geometry)

    def test_brush(self):
        self.term.runtime._input = lambda: b"red red "*60
        self.submit('vscan red |>> vrel --project="offset,line"')
        self.plot()
        self.display(850, 368)
        grid = self.app.grid
        field = grid.plot_bounds.field
        x, y = field.x+20, field.y
        self.app.pointer("down", x, y+field.h//4)
        self.app.pointer("move", x, y+3*field.h//4)
        self.display(850, 368)
        self.app.pointer("up", x, y+3*field.h//4)
        low, high = grid.band.limits
        self.assertLess(0, low)
        self.assertLess(high, 476)
        self.assertEqual(self.term.line, "")
        self.key("return", True)
        self.assertFalse(self.term.busy)
        self.assertEqual(self.term.line, 'vscan red |>> vrel --project="offset,line"'
                         +f' |>> vrel --field=@offset --ge={low} --lt={high+1}')
        self.assertFalse(grid.visible)
        self.key("return")
        self.assertEqual(self.term.poll(wait=True), 0)
        self.app.poll()
        t = self.term.table
        self.assertEqual([t.value(i, 0) for i in range(t.count)],
                         [i for i in range(0, 480, 4) if low <= i <= high])

    def test_brush_guards(self):
        from glass_brush import Band, filtered
        self.term.runtime._input = lambda: b"x x x"
        self.submit("vscan x")
        self.plot()
        self.display(500, 390)
        t = self.term.table
        whole = Band(0, 65535, (0, (1 << 64)-1))
        self.assertEqual(filtered(self.term.runtime, t, whole), "vscan x |>> vrel --field=@offset --ge=0")
        for command in ("vscan x; vscan x", None, "vscan --metrics", "vscan x |>> vrel --count"):
            t.command = command
            with self.assertRaises(ValueError):
                filtered(self.term.runtime, t, whole)
        f = self.app.grid.plot_bounds.field
        self.app.pointer("down", f.x+1, f.y+2)
        self.app.pointer("up", f.x+1, f.y+18)
        with self.assertRaises(ValueError):
            self.app.key("return", True, False)
        self.key("escape")
        self.assertTrue(self.app.grid.plotting)
        self.assertIsNone(self.app.grid.band)
        self.assertFalse(self.term.line)

    def test_brush_file(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from oxbow import Volume, format_volume
        from wallet import RO
        from glass_brush import Band, filtered
        path = Path(self.enterContext(TemporaryDirectory()))/"oxbow"
        format_volume(path, blocks=64)
        fs = self.enterContext(Volume(path))
        fs.mkdir("work")
        fs.write("work/infø", "β β β".encode())
        wallet = Wallet.attach(fs, "work", RO)
        self.term = self.enterContext(Console(wallet, SimpleNamespace(store=None, vault=None), greet=False))
        self.app = ConsoleApp(self.term)
        self.submit('vscan "β" < path"infø"')
        self.plot()
        line = filtered(self.term.runtime, self.term.table, Band(0, 65535, (2, 5)))
        self.assertEqual(line, 'vscan "β" |>> vrel --field=@offset --ge=2 --lt=6 < path"infø"')
        self.submit(line)
        self.assertEqual(self.term.table.count, 1)
        self.assertEqual(self.term.table.value(0, 0), 3)

    def test_plot_retirement(self):
        table = self.load()
        view = table.pages[0].data
        go, started = Event(), Event()

        def reader(_, values):
            started.set()
            go.wait(5)
            return tuple(values)

        with patch("glass_plot.render", side_effect=reader):
            self.key("p", True)
            self.assertTrue(started.wait(5))
            self.assertFalse(table.sort(self.term.worker, 0))
            self.assertFalse(table.plot(self.term.worker, 0))
            self.key("escape")
            self.assertFalse(self.app.grid.plotting)
            task = table.pending[1]
            table.close()
            go.set()
            self.assertEqual(task.result(timeout=5), (7, 1, 5, 3, 4, 5))
            self.term.worker.submit(lambda: None).result(timeout=5)
        self.assertRaises(ValueError, bytes, view)
        self.assertIsNone(table.chart)

    def test_plot_error(self):
        table = self.load()
        with patch("glass_plot.render", side_effect=ValueError("bad frame")):
            self.key("p", True)
            self.assertRaises(ValueError, table.pending[1].result, timeout=5)
            self.app.poll()
        self.assertFalse(self.app.grid.plotting)
        self.assertEqual(self.app.grid.failed, "Plot unavailable")
        self.assertIsNone(table.pending)
        self.assertEqual(table.value(0, 0), 7)
        self.display()

    def test_printable(self):
        layout = Layout(("event",), frozenset({"event"}))
        self.term.terminal(Stream.table(layout, [dict(event="a\nb\x1b\u202ec")]))
        self.term.table = self.term.terminal.take()
        self.display()
        self.key("home")
        self.assertEqual(self.app.selection(self.app.version()), "a�b��c")


if __name__ == "__main__":
    unittest.main(verbosity=2)

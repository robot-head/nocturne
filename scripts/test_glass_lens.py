import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from glass_layout import Layer, compose, engine, ROW
from glass_desktop import CONDUIT, Desktop
from glass_lens import Lens, Preferences, decode, ENTRY, MAGIC
from prism_columns import Batch, Layout
from test_glass_desktop import options


class Meridian(unittest.TestCase):
    def setUp(self):
        self.layout = Layout(("path", "size", "mode"), frozenset({"path"}))
        self.path = Path(self.enterContext(TemporaryDirectory()))/"views"

    def current(self, required=1):
        return Lens(Preferences(self.path), self.layout, required=required, modes=7)

    def test_projection(self):
        lens = self.current()
        original = Batch.from_rows(self.layout, [dict(path="main.ves", size=42, mode=3)])
        lens.reshape(1, 2, 4)
        projected = original.project(lens.columns)
        self.assertIs(projected.data, original.data)
        self.assertEqual(projected.row(0), {"path": "main.ves", "size": 42})
        self.assertEqual(self.current().wire, lens.wire)
        self.assertEqual(self.path.stat().st_size, 4+ENTRY.size)
        self.assertEqual(self.current(5).mask, 7)
        for arg in ((3, 2, 0), (0, 0, 1), (1, 1, 8), (0, 0, 65536), (2, 4, 2)):
            before = self.path.read_bytes()
            with self.assertRaises(ValueError):
                lens.reshape(*arg)
            self.assertEqual(self.path.read_bytes(), before)
        other = Lens(Preferences(self.path), Layout(("name", "size", "mode")), required=1)
        self.assertNotEqual(other.schema, lens.schema)
        self.assertEqual(other.mode, 0)

    def test_atomic_mount(self):
        lens = self.current()
        valid = Layer(2, 1, 0, 0, 40, 40, lens=lens.wire)
        self.assertEqual(compose(40, 40, [valid], pointer=(0, 0)).hit.owner, 2)
        schema, contract, stored, shape = lens.wire
        for row in ((schema+1, contract, stored, shape), (schema, contract, 0, shape),
                    (schema, contract, stored, 0), (schema, contract, stored, shape ^ 1),
                    (schema, contract, stored, 1 << 30), (schema, contract, stored, shape | 3 << 16),
                    (schema, contract | 1 << 41, stored, shape)):
            with self.assertRaises(PermissionError):
                compose(40, 40, [valid, Layer(3, 2, 0, 0, 40, 40, lens=row)])
        out = bytearray(b"x"*72)
        raw = ROW.pack(2, 1, 0, 1, 0, 0, 40, 40)
        self.assertFalse(engine().call("compose_lenses", 40, 40, 0, 0, raw, bytes(24), out))
        self.assertEqual(out, b"x"*72)

    def test_files(self):
        item = ENTRY.pack(1, 1)
        for data in (b"", MAGIC+b"x", b"test"+item, MAGIC+item*2,
                     MAGIC+ENTRY.pack(1, 0), MAGIC+ENTRY.pack(1, 1 << 20)):
            with self.assertRaises(ValueError):
                decode(data)
        first = self.current()
        first.reshape(1, 1)
        stale = self.current()
        first.reshape(2, 2)
        with self.assertRaises(OSError):
            stale.reshape(0, 0)
        self.assertEqual(self.current().wire, first.wire)
        link = self.path.with_suffix(".link")
        link.symlink_to(self.path)
        with self.assertRaises(OSError):
            Preferences(link)

    def test_grid(self):
        args = options()
        args.lens_state = self.path
        for attempt in range(2):
            with Desktop(args, 1400, 820) as d:
                d.console.runtime._input = lambda: b"red blue red\nred\n"
                d.text("vscan red")
                d.key("return")
                self.assertEqual(d.console.poll(wait=True), 0)
                d.tick()
                app = d.apps[CONDUIT]
                table = d.console.table
                source = table.pages[0].data
                if not attempt:
                    d.key("m", meta=True)
                    self.assertEqual(d.shell.panel, "reshape")
                    d.scene().finish()
                    target = next(r for r, item in d.shell.targets if item[1][2].toggle == 2)
                    d.pointer("down", target.x+9, target.y+4)
                    self.assertFalse(d.shell.panel)
                self.assertIs(table.pages[0].data, source)
                self.assertEqual(app.grid.columns, (0, 2))
                d.key("right")
                self.assertEqual(app.selection(app.version()), str(table.value(0, 2)))
                d.key("return")
                table.pending[1].result(timeout=120)
                d.tick()
                self.assertEqual(table.sorted_by, (2, False))
                d.key("p", ctrl=True)
                table.pending[1].result(timeout=120)
                d.tick()
                self.assertEqual(table.chart.column, 2)
                d.key("p", ctrl=True)
                for detail in (1, 2, 3, 0):
                    app.reshape(1, detail, 0)
                    frame = d.scene().finish().packet
                    self.assertEqual(b"Record 1" in frame, bool(detail))
                self.assertIs(table.pages[0].data, source)


if __name__ == "__main__":
    unittest.main(verbosity=2)

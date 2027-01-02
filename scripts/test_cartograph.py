from pathlib import Path
import json
from tempfile import TemporaryDirectory
import unittest

from cartograph import Explorer, HISTORY, suffix
from glass_desktop import CARTOGRAPH, CONDUIT, FOLIO, Desktop
from glass_lens import Preferences
from oxbow import Volume, format_volume
from test_glass_desktop import options
from vesh_runtime import Runtime
from wallet import DIRECTORY, RO, Right, Wallet


class CartographTests(unittest.TestCase):
    def setUp(self):
        self.disk = Path(self.enterContext(TemporaryDirectory()))/"atlas.oxbow"
        format_volume(self.disk, blocks=128)
        with Volume(self.disk) as v:
            v.mkdir("work")
            v.write("outside", b"private")

    def grant(self):
        v = self.enterContext(Volume(self.disk))
        return Wallet.attach(v, "work", DIRECTORY | Right.NETWORK)

    def desktop(self):
        args = options()
        args.image, args.cwd = str(self.disk), "work"
        args.app = "cartograph"
        args.write = args.unlink = True
        return self.enterContext(Desktop(args, 1280, 720))

    def check_plan(self, m):
        output = []
        with Runtime(m.wallet, lambda stream: output.append(stream.as_bytes())) as r:
            r.run(m.pipeline())
        got = [json.loads(row) for row in b"".join(output).splitlines()]
        self.assertEqual(got, [m.batch.row(i) for i in m.order])

    def test_grant(self):
        with self.assertRaises(PermissionError):
            Explorer(Wallet(), Preferences())
        with Desktop(options(), 640, 440) as d:
            d.show(CARTOGRAPH)
            d.scene().finish()
            self.assertIsNone(d.apps[CARTOGRAPH].model)
            d.key("return")
            self.assertEqual(d.desk.front, CARTOGRAPH)
        w = self.grant()
        m = Explorer(w, Preferences())
        self.assertEqual(m.wallet.rights, DIRECTORY)
        self.assertEqual(m.order, [])
        self.check_plan(m)
        with self.assertRaises((ValueError, PermissionError)):
            m.refresh(b"..")
        with self.assertRaises(ValueError):
            m.enter(0)
        with self.assertRaises(ValueError):
            suffix(4, 1, False)

    def test_sculpt(self):
        w = self.grant()
        name = r'note" |> exit \β'
        w.mkdir(name)
        for i in range(19):
            w.write(f"{name}/file{i}", b"x"*(i%7+1))
        m = Explorer(w, Preferences())
        self.assertTrue(m.enter(0))
        self.assertEqual(m.source.address, name.encode())
        self.check_plan(m)
        m.filter(1, 4, True)
        self.check_plan(m)
        storage = m.batch.data
        m.reshape(1, 1, 4)
        self.assertIs(m.batch.data, storage)
        self.assertNotIn("mode", m.batch.layout.names)
        self.check_plan(m)
        m.filter(0, 5, True)
        self.check_plan(m)
        for bad in ((2, 0, False), (4, 0, True), (0, -1, True), (0, 2**64, False)):
            with self.assertRaises(ValueError):
                m.filter(*bad)
        for bit in (2, 16):
            with self.assertRaises(ValueError):
                m.reshape(1, 0, bit)
        m.parent()
        self.assertEqual(m.source.address, b"")
        w.mkdir("two\nlines")
        m.refresh(b"two\nlines")
        with self.assertRaises(ValueError):
            m.pipeline()

    def test_lineage(self):
        w = self.grant()
        content = b"a"*7000
        w.write("a", content)
        w.reflink("a", w, "b")
        w.write("c", content)
        m = Explorer(w, Preferences())
        old = m.source
        self.assertEqual(old.peers, (2, 1, 0))
        w.write("b", b"edited")
        m.refresh()
        self.assertEqual(m.source.peers, (0, 0, 0))
        m.seek(0)
        self.assertIs(m.source, old)
        self.assertFalse(m.live)
        self.assertEqual(old.peers, (2, 1, 0))
        with self.assertRaises(ValueError):
            m.enter(0)
        with self.assertRaises(ValueError):
            m.pipeline()
        for i in range(HISTORY+2):
            w.write("b", b"d"*(i+1))
            m.refresh()
        self.assertEqual(len(m.history), HISTORY)
        self.assertNotIn(old.generation, {p.generation for p in m.history})

    def test_replaced(self):
        w = self.grant()
        w.mkdir("src")
        m = Explorer(w, Preferences())
        w.remove("src")
        w.mkdir("src")
        with self.assertRaises(OSError):
            m.enter(0)
        self.assertEqual(m.source.address, b"")
        m.refresh()
        m.enter(0)
        w.move("src", w, "renamed")
        w.mkdir("src")
        with self.assertRaises(OSError):
            m.refresh()

    def test_open(self):
        d = self.desktop()
        w = d.wallet
        app = d.apps[CARTOGRAPH]
        folio = d.apps[FOLIO]
        w.mkdir("src")
        w.write("src/main.ves", b"evening")
        d.key("r", ctrl=True)
        d.scene().finish()
        d.key("return")
        self.assertEqual(app.model.source.address, b"src")
        d.key("return")
        self.assertEqual(d.desk.front, FOLIO)
        self.assertFalse(d.desk.windows[CARTOGRAPH].zoom)
        self.assertEqual(folio.editor.tree.text(), "evening")
        d.text("x")
        d.show(CARTOGRAPH)
        d.key("return")
        self.assertIn("Save changes", d.status)
        self.assertEqual(d.desk.front, CARTOGRAPH)
        self.assertTrue(folio.editor.dirty)
        self.assertIsNone(folio.dialog)
        folio.key("z", True, False)
        w.remove("src/main.ves")
        w.write("src/main.ves", b"replacement")
        d.key("return")
        self.assertEqual(d.desk.front, CARTOGRAPH)
        self.assertEqual(folio.editor.tree.text(), "evening")
        w.write("src/main.ves", b"\xff")
        d.key("r", ctrl=True)
        d.key("return")
        self.assertEqual(d.desk.front, CARTOGRAPH)
        self.assertIsNone(folio.dialog)
        self.assertEqual(folio.editor.tree.text(), "evening")

    def test_interaction(self):
        d = self.desktop()
        w = d.wallet
        for i in (20, 30, 90):
            w.write(f"data{i}", b"y"*i)
        app = d.apps[CARTOGRAPH]
        m = app.model
        d.tick()
        d.key("tab")
        self.assertEqual(m.lens.mode, 1)
        d.scene().finish()
        slider = next(b for b, action, _ in app.targets if action == "brush")
        x, y = slider.x+slider.w//2, slider.y+7
        d.pointer("down", x, y, twice=True)
        d.pointer("up", x, y)
        self.assertIsNone(app.brush)
        self.assertEqual(m.order, [2])
        d.key("f", ctrl=True)
        d.text("28")
        d.key("return")
        self.assertEqual(m.order, [1, 2])
        d.key("down")
        d.key("tab")
        self.assertEqual(m.lens.mode, 2)
        self.assertEqual(app.current(), 2)
        d.key("m", meta=True)
        self.assertEqual(d.shell.panel, "reshape")
        d.key("escape")
        d.resize(640, 440)
        for _ in range(3):
            d.key("tab")
            d.scene().finish()
        d.key("return", ctrl=True)
        self.assertEqual(d.desk.front, CONDUIT)
        self.assertEqual(d.console.line, m.pipeline())
        d.show(CARTOGRAPH)
        d.key("escape")
        d.key("return", ctrl=True)
        self.assertEqual(d.desk.front, CARTOGRAPH)
        self.assertIn("--ge=28", d.console.line)
        d.scene().finish()
        row = next(b for b, action, _ in app.targets if action == "row")
        d.pointer("down", row.x+35, row.y+8, twice=True)
        d.pointer("up", row.x+35, row.y+8)
        self.assertEqual(d.desk.front, FOLIO)


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Physical selection, drag, bounded grant redemption and stale folder checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import quote

from glass_desktop import CARTOGRAPH, CONDUIT, Desktop, FOLIO, LUMEN
from glass_input import Gesture
from lumen_frames import resolve
from lumen_origin import Denied
from oxbow import Volume, format_volume
from test_glass_desktop import options
from vesh_plan import Compiler
from wallet import RO


class Powerbox(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(TemporaryDirectory()))/"work.ox"
        format_volume(path)
        self.filename = "two words#β.html"
        with Volume(path) as v:
            v.mkdir("work")
            v.mkdir("work/src")
            v.write("work/outside", b"other")
            v.write("work/src/"+self.filename, b"<p>inside</p>")
        args = options()
        args.image, args.cwd = str(path), "work"
        args.write = args.unlink = True
        self.d = self.enterContext(Desktop(args, 1540, 840))
        self.d.show(LUMEN)
        self.d.show(CARTOGRAPH)
        self.app = self.d.apps[CARTOGRAPH]
        self.term = self.d.console
        self.rt = self.term.runtime
        self.lumen = self.d.apps[LUMEN]
        self.browser = self.lumen.browser

    def drag(self, target):
        d = self.d
        d.show(CARTOGRAPH)
        d.key("f12")
        d.scene().finish()
        a, b = (d.desk.bounds(k) for k in (CARTOGRAPH, target))
        self.assertNotEqual(a, b)
        d.pointer("down", a.x+32, a.y+96)
        d.pointer("move", b.x+28, b.y+96)
        self.assertIsNotNone(d.desk.seat.offer)
        d.pointer("up", b.x+28, b.y+96)
        self.assertIsNone(d.desk.seat.offer)
        self.assertEqual(d.desk.front, target)
        self.assertTrue(d.desk.seat.xray)
        status = d.status
        d.key("escape")
        return status

    def test_terminal(self):
        self.drag(CONDUIT)
        self.assertFalse(self.term.busy)
        self.assertEqual(self.term.line, "lsd [@cwd=drop1]")
        child = self.rt.bindings.caps["drop1"]
        self.assertEqual(child.rights, RO)
        self.assertIn("drop1:r", self.d.apps[CONDUIT].badge())
        self.assertEqual(child.read(self.filename), b"<p>inside</p>")
        with self.assertRaises(FileNotFoundError):
            child.read("outside")
        with self.assertRaises(PermissionError):
            child.write("new", b"x")
        with self.assertRaises(ValueError):
            Compiler(self.rt.wallet, self.rt.bindings).compile("unlink [@cwd=drop1] file")
        self.d.key("return")
        self.assertEqual(self.term.poll(wait=True), 0)
        self.assertNotIn("outside", self.term.tape.snapshot()[1][-1].text)
        self.term.insert("unfinished")
        self.drag(CONDUIT)
        self.assertEqual(self.term.line, "unfinished")
        self.assertNotIn("drop2", self.rt.bindings.caps)
        self.d.wallet.move("src", self.d.wallet, "old")
        self.d.wallet.mkdir("src")
        self.d.wallet.write("src/"+self.filename, b"swapped")
        with self.assertRaises(OSError):
            child.read(self.filename)

    def test_lumen(self):
        self.drag(LUMEN)
        prefix = "oxbow+drop1:"
        self.assertTrue(self.lumen.editing)
        self.assertEqual(self.lumen.url, prefix)
        self.assertFalse(self.browser.busy)
        self.assertEqual(self.browser.loader._folders["oxbow+drop1"].rights, RO)
        self.d.key("return")
        self.browser.future.result(30)
        self.d.tick()
        root = self.browser.root
        self.assertEqual(root.origin, prefix)
        address = prefix+quote(self.filename)
        self.assertIn(address, root.page.text())
        self.assertNotIn("outside", root.page.text())
        with self.assertRaises(Denied):
            resolve(root, "https://example.com/")
        for bad in ("../outside", "/outside", "%2e%2e/outside", "src%2Foutside", "%00"):
            with self.assertRaises((Denied, ValueError)):
                self.browser.loader.direct(prefix+bad)
        with self.assertRaises(Denied):
            self.browser.loader.direct("oxbow+drop2:x")
        self.browser.direct(address)
        self.browser.future.result(30)
        self.d.tick()
        self.assertIn("inside", self.browser.root.page.text())
        self.assertEqual(self.browser.root.origin, prefix)
        with self.assertRaises(Denied):
            resolve(self.browser.root, address)
        self.d.wallet.move("src", self.d.wallet, "old")
        self.d.wallet.mkdir("src")
        self.d.wallet.write("src/"+self.filename, b"changed")
        self.browser.direct(address)
        with self.assertRaises(OSError):
            self.browser.future.result(30)
        self.d.tick()
        self.assertIn("inside", self.browser.root.page.text())

    def test_gesture(self):
        d = self.d
        d.key("f12")
        d.key("c", ctrl=True, shift=True)
        d.desk.focus(CONDUIT)
        d.key("v", ctrl=True, shift=True)
        self.assertEqual(self.term.line, "src")
        self.assertNotIn("drop1", self.rt.bindings.caps)
        d.key("escape")
        d.key("u", ctrl=True)
        status = self.drag(FOLIO)
        self.assertFalse(d.apps[FOLIO].editor.dirty)
        self.assertIn("cannot accept", status)
        d.show(CARTOGRAPH)
        d.key("f12")
        d._gesture(Gesture.DRAG)
        self.app.scroll(1)
        d.desk.focus(CONDUIT)
        d._gesture(Gesture.DROP)
        self.assertFalse(self.term.line)
        self.assertNotIn("drop1", self.rt.bindings.caps)
        d.key("escape")

    def test_stale(self):
        d = self.d
        d.key("f12")
        d._gesture(Gesture.DRAG)
        d.wallet.write("src/new", b"other")
        d.desk.focus(CONDUIT)
        d._gesture(Gesture.DROP)
        self.assertIn("changed", d.status)
        self.assertNotIn("drop1", self.rt.bindings.caps)
        d.key("escape")
        d.show(CARTOGRAPH)
        d.key("r", ctrl=True)
        d.key("[")
        d.key("f12")
        d._gesture(Gesture.DRAG)
        d.desk.focus(LUMEN)
        d._gesture(Gesture.DROP)
        self.assertIn("historical", d.status)
        self.assertFalse(self.browser.loader._folders)


if __name__ == "__main__":
    unittest.main(verbosity=2)

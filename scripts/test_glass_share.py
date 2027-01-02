"""The compositor mounts one borrowed TIL1 source under a selected live document."""
import unittest
from unittest.mock import patch

from glass_desktop import CONDUIT, FOLIO, LUMEN, Desktop
from glass_input import Gesture
from test_glass_desktop import options
from workspace_doc import Document


class Sharing(unittest.TestCase):
    def setUp(self):
        d = self.d = self.enterContext(Desktop(options(), 1440, 840))
        d.desk.set_tiling(True)
        d.console.runtime._input = lambda: b"blue red "*112
        d.text("vscan red")
        d.key("return")
        self.assertEqual(d.console.poll(wait=True), 0)
        d.tick()
        self.grid = d.apps[CONDUIT].grid
        d.key("p", ctrl=True)
        self.grid.table.pending[1].result(20)
        d.tick()
        d.scene().finish()
        self.assertTrue(self.grid.plotting)
        self.assertFalse(self.grid.selected)

    def drop(self, target):
        d = self.d
        d.show(target)
        d.show(CONDUIT)
        d.key("f12")
        d.scene().finish()
        a, b = (d.desk.bounds(k) for k in (CONDUIT, target))
        d.pointer("down", a.x+17, a.y+100)
        d.pointer("move", b.x+25, b.y+95)
        self.assertTrue(d.desk.seat.offer)
        d.pointer("up", b.x+25, b.y+95)
        self.assertFalse(d.desk.seat.offer)
        self.assertIn(target, d.desk.shares)
        self.assertFalse(d.desk.layout().hit)
        self.assertFalse(d.desk.children)
        d.key("escape")
        self.assertIn(b"Live plot", d.scene().finish().packet)
        return d.desk.shares[target]

    def test_mount(self):
        d = self.d
        table = self.grid.table
        editor = d.apps[FOLIO].editor
        prior = editor.document.identity, editor.revision, editor.choices
        with patch.object(Document, "export", side_effect=AssertionError("unexpected serialization")):
            holder = self.drop(FOLIO)
        self.assertIs(holder.chart(), table.chart)
        self.assertIs(holder.grid(), self.grid)
        self.assertEqual(prior, (editor.document.identity, editor.revision, editor.choices))
        self.assertEqual(d.apps[FOLIO].wallet.rights, 0)
        a = holder.area.field
        point = a.x+a.w-2, a.y+12
        hit = d.desk.layout(point).hit
        self.assertEqual((hit.depth, hit.owner), (2, CONDUIT))
        for phase in ("down", "up"):
            d.pointer(phase, *point)
        self.assertEqual(d.desk.front, FOLIO)
        self.assertEqual(self.grid.row, table.count-1)
        self.assertEqual(prior, (editor.document.identity, editor.revision, editor.choices))
        d.scene().finish()
        self.assertEqual(d.damage, 2)
        d.scene().finish()
        self.assertEqual(d.damage, 0)
        d.text("a local note")
        d.scene().finish()
        self.assertIs(d.desk.shares[FOLIO], holder)
        d.desk.focus(CONDUIT)
        d.key("home")
        d.scene().finish()
        self.assertEqual(holder.grid().row, 0)
        b = holder.bounds
        d.pointer("down", b.x+b.w-20, b.y+12)
        d.pointer("up", b.x+b.w-20, b.y+12)
        self.assertNotIn(b"Live plot", d.scene().finish().packet)
        self.assertFalse(d.desk.shares)
        self.assertFalse(table.closed)

    def test_retire(self):
        d = self.d
        v = self.drop(FOLIO)
        d.show(CONDUIT)
        d.text("vscan blue")
        d.key("return")
        self.assertTrue(self.grid.table.closed)
        self.assertNotIn(b"Live plot", d.scene().finish().packet)
        self.assertFalse(v.live(d.desk.windows))
        self.assertEqual(d.console.poll(wait=True), 0)
        d.tick()
        d.scene().finish()
        self.assertFalse(d.desk.shares)

    def test_document(self):
        d = self.d
        self.drop(FOLIO)
        from folio import Editor
        d.apps[FOLIO].editor = Editor(Document("new"))
        d.scene().finish()
        self.assertFalse(d.desk.shares)
        holder = self.drop(LUMEN)
        browser = d.apps[LUMEN].browser
        self.assertIs(holder.anchor(), browser.root)
        self.assertNotIn("Live plot", browser.root.page.text())
        browser.direct("lumen:origins")
        browser.future.result(30)
        d.tick()
        d.scene().finish()
        self.assertFalse(d.desk.shares)

    def test_visibility(self):
        d = self.d
        self.drop(FOLIO)
        d.resize(640, 440)
        self.assertIn(b"F11   Expand", d.scene().finish().packet)
        d.resize(1456, 813)
        d.desk.hide(CONDUIT)
        self.assertIn(b"Live plot", d.scene().finish().packet)
        d.desk.hide(CONDUIT, close=True)
        self.assertNotIn(b"Live plot", d.scene().finish().packet)
        d.show(CONDUIT)
        d.scene().finish()
        self.assertFalse(d.desk.children)

    def test_stale(self):
        d = self.d
        d.key("f12")
        d._gesture(Gesture.DRAG)
        self.grid.scroll(1)
        d.desk.focus(FOLIO)
        d._gesture(Gesture.DROP)
        self.assertFalse(d.desk.shares)
        self.assertFalse(d.desk.seat.offer)
        d.key("escape")
        self.drop(FOLIO)
        d.show(CONDUIT)
        d.key("return")
        d.scene().finish()
        self.assertFalse(d.desk.shares)


if __name__ == "__main__":
    unittest.main(verbosity=2)

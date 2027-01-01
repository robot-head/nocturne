"""Folio input, Lense and Chronicle share a single immutable source revision."""
from concurrent.futures import Future
from struct import pack
import unittest

from atelier_checker import Report
from chronicle import ADDRESS, Op, Record
from glass_atelier import Request
from glass_desktop import FOLIO, Desktop
from glass_folio import FolioApp
from glass_manager import Rect
from glass_render import Scene
from test_atelier_completion import CONSUME, GOOD
from test_atelier_lense import INC
from test_glass_desktop import options
from wallet import Wallet


class Editor(unittest.TestCase):
    def setUp(self):
        self.app = FolioApp(Wallet(), atelier=True)
        self.addCleanup(self.app.close)
        self.lens = self.app.studio
        self.doc = self.app.editor

    def replace(self, source):
        self.doc.select(0, len(self.doc.tree))
        self.doc.insert(source)

    def paint(self, w=1060, h=560):
        scene = Scene(w, h)
        self.app.paint(scene, Rect(0, 0, w, h), True, True)
        return scene.finish().packet

    def test_starter(self):
        self.assertIn(b"Consume   pending", self.paint())
        self.app.key("j", True, False)
        self.lens.request.future.result()
        self.app.poll()
        self.assertIn(b"finish(sink pending)", self.paint())
        self.app.key("tab", False, False)
        self.assertIn("finish(sink pending)", self.doc.tree.text())
        self.assertNotIn("?retire", self.doc.tree.text())

    def test_goals_and_jump(self):
        self.replace(INC)
        self.doc.select(INC.index("n +"))
        scene = self.paint()
        self.assertIn(b"n = 255", scene)
        self.assertIn(b"SUNDANCE", scene)
        self.app.key("k", True, False)
        self.assertEqual(self.lens.tab, 1)
        self.assertIn(b"n = 255", self.paint())
        rect, span = self.lens.targets[0]
        self.app.pointer("down", rect.x+5, rect.y+2)
        self.assertEqual(self.doc.point, span.start)
        self.assertIn(b"LENSE", self.paint(364, 239))
        self.app.key("l", True, False)
        self.assertNotIn(b"LENSE", self.paint())
        self.app.key("l", True, False)
        self.assertIn(b"LENSE", self.paint())

    def test_foreign_revision(self):
        self.replace(INC)
        self.paint()
        future = Future()
        self.lens.request = Request(self.lens.stamp, "Checker", future)
        self.doc.insert(" ")
        future.set_result(Report())
        self.assertTrue(self.app.poll())
        self.assertFalse(self.lens.results)
        self.assertNotIn(b"CHECKED", self.paint())

    def test_ghost(self):
        self.replace(CONSUME)
        self.doc.select(CONSUME.index("?close"))
        self.assertIn(b"Consume   f", self.paint())
        self.app.key("j", True, False)
        self.lens.request.future.result()
        self.app.poll()
        self.assertIn(b"CHECKED EDITS", self.paint())
        self.assertEqual(self.doc.tree.text(), CONSUME)
        self.app.key("tab", False, False)
        self.assertEqual(self.doc.tree.text(), GOOD)
        self.app.key("z", True, False)
        self.assertEqual(self.doc.tree.text(), CONSUME)
        self.assertNotIn(b"CHECKED EDITS", self.paint())

    def test_trace(self):
        source = self.doc.tree.text().encode()
        stream = Record(source)
        for n in (37, 42):
            stream.call(Op.WRITE, 2, 0, ADDRESS.pack(0)+pack("<Q", n), bytes)
        other = FolioApp(Wallet(), trace=stream.seal())
        self.addCleanup(other.close)
        self.app = other
        self.assertIn(b"000000000000002a", self.paint())
        other.key("left", True, False)
        self.assertIn(b"0000000000000025", self.paint())
        other.insert("// edit")
        self.assertIn(b"matching trace", self.paint())
        self.assertIsNone(other.studio.cursor)


class Client(unittest.TestCase):
    def test_desktop(self):
        args = options()
        args.atelier = True
        desk = self.enterContext(Desktop(args, 1280, 804))
        self.assertEqual(desk.desk.front, FOLIO)
        self.assertIn(b"LENSE", desk.scene().finish().packet)
        desk.key("k", ctrl=True)
        self.assertEqual(desk.apps[FOLIO].studio.tab, 1)
        desk.resize(640, 440)
        self.assertIn(b"LENSE", desk.scene().finish().packet)
        desk.key("l", ctrl=True)
        self.assertNotIn(b"LENSE", desk.scene().finish().packet)


if __name__ == "__main__":
    unittest.main(verbosity=2)

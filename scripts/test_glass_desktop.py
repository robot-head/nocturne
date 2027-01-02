from datetime import datetime
from types import SimpleNamespace
import unittest

from glass_desktop import CONDUIT, FOLIO, Desktop, Presenter
from glass_manager import Rect
from glass_render import Scene

NOW = datetime(2026, 2, 2, 11, 15)


def options():
    return SimpleNamespace(image=None, cwd=None, write=False, unlink=False, file=None,
                           vault=None, store=None)


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.d = self.enterContext(Desktop(options(), 1560, 910))

    def test_memoized_ink(self):
        d = self.d
        a = d.scene(now=NOW).finish()
        self.assertEqual(d.damage, 2)
        first = d._cache.copy()
        b = d.scene(now=NOW).finish()
        self.assertEqual(a.packet, b.packet)
        self.assertEqual(d.damage, 0)
        self.assertIs(d._cache[CONDUIT], first[CONDUIT])
        d.text("p")
        c = d.scene(now=NOW).finish()
        self.assertNotEqual(b.packet, c.packet)
        self.assertEqual(d.damage, 1)
        self.assertIs(d._cache[FOLIO], first[FOLIO])
        d.resize(640, 440)
        self.assertEqual(d.scene(now=NOW).finish().width, 640)
        # A single 320×200 minimum-size pane fits at this resolution.
        # The hidden editor does not keep a scanout-sized layer alive.
        self.assertNotIn(FOLIO, d._cache)
        d.key("tab", alt=True)
        d.scene(now=NOW).finish()
        self.assertIsNot(d._cache[FOLIO], first[FOLIO])
        frame = Scene(8, 9)
        with self.assertRaises(ValueError):
            frame.extend(frame)
        with self.assertRaises(ValueError):
            frame.extend(Scene(9, 8))

    def test_window(self):
        d = self.d
        d.scene(now=NOW)
        box = d.desk.bounds(FOLIO)
        x, y = box.x+70, box.y+18
        d.pointer("down", x, y)
        d.pointer("move", x-40, y+10)
        d.pointer("up", x-50, y+10)
        self.assertEqual(d.desk.bounds(FOLIO), Rect(box.x-50, box.y+10, box.w, box.h))
        d.key("f11")
        self.assertEqual(d.desk.bounds(FOLIO), d.desk.arena)
        d.key("2", ctrl=True, shift=True)
        self.assertEqual(d.desk.visible(), [FOLIO])
        d.key("1", ctrl=True)
        self.assertEqual(d.desk.front, CONDUIT)
        d.key("3", ctrl=True)
        self.assertFalse(d.desk.front)
        d.scene(now=NOW).finish()

    def test_table_transfer(self):
        d = self.d
        d.console.runtime._input = lambda: b"red red red"
        d.text("vscan red")
        d.key("return")
        self.assertEqual(d.console.poll(wait=True), 0)
        d.tick()
        d.scene(now=NOW).finish()
        d.key("down")
        d.key("c", ctrl=True, shift=True)
        self.assertFalse(d.desk.seat.offer)
        d.key("f12")
        d.key("c", ctrl=True, shift=True)
        self.assertTrue(d.desk.seat.offer)
        d.key("tab", alt=True)
        editor = d.apps[FOLIO].editor
        editor.select(0)
        old = editor.tree.text()
        d.key("v", ctrl=True, shift=True)
        self.assertEqual(editor.tree.text(), "4"+old)
        self.assertFalse(d.desk.seat.offer)

    def test_transfer(self):
        d = self.d
        d.scene(now=NOW)
        d.key("tab", alt=True)
        d.key("home", ctrl=True)
        d.key("end", shift=True)
        app = d.apps[FOLIO]
        text = app.editor.selected()
        self.assertTrue(text)
        d.key("c", ctrl=True, shift=True)
        self.assertFalse(d.desk.seat.offer)
        d.key("f12")
        d.text("block this message")
        self.assertFalse(app.editor.dirty)
        d.key("c", ctrl=True, shift=True)
        self.assertTrue(d.desk.seat.offer)
        d.key("tab", alt=True)
        d.key("v", ctrl=True, shift=True)
        d.key("v", ctrl=True, shift=True)
        self.assertEqual(d.console.line, text)
        d.key("escape")
        self.assertFalse(d.desk.seat.xray)
        d.key("u", ctrl=True)
        self.assertFalse(d.console.line)
        d.key("tab", alt=True)
        d.text("new")
        self.assertTrue(app.editor.dirty)
        d.request_quit()
        self.assertFalse(d.quit)
        d.request_quit()
        self.assertTrue(d.quit)

    def test_scanout(self):
        d = self.d
        d.resize(840, 558)
        with Presenter() as display:
            frames = []

            def sink(buf):
                self.assertTrue(buf.readonly)
                self.assertEqual(len(buf), 840*558*4)
                frames.append(bytes(buf))

            a = display.present(d, sink, now=NOW)
            self.assertEqual(a.active, 1)
            d.key("f12")
            b = display.present(d, sink, now=NOW)
            if b is None:
                # A physical GPU may deliver a frame before the second tick.
                display.clock.epoch -= 10_000_000
                b = display.present(d, sink, now=NOW)
            self.assertEqual(b.recycled, 1)
            self.assertNotEqual(frames[0], frames[1])
            r = d.desk.bounds(CONDUIT)
            i = 4*((r.y+52)*840+r.x+26)
            self.assertEqual(frames[1][i:i+4].hex(), "0c1925ff")


if __name__ == "__main__":
    unittest.main(verbosity=2)

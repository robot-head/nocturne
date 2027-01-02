"""The shell owns placement, overlays and routing independently of each app."""
from itertools import combinations
import random
import unittest

import glass_chrome as ui
from glass_desktop import CONDUIT, FOLIO, Desktop
from glass_manager import Rect, tiles
from glass_shell import overview
from test_glass_desktop import options


class Mason(unittest.TestCase):
    def test_geometry(self):
        rng = random.Random(42)
        inputs = [(w, h, n) for w in (319, 320, 643, 644, 904, 1196, 1236, 1280, 4096)
                  for h in (199, 200, 404, 420, 640, 4096) for n in range(1, 9)]
        inputs.extend((rng.randint(300, 4096), rng.randint(150, 4096), rng.randint(1, 32))
                      for _ in range(1024))
        for w, h, n in inputs:
            arena = Rect(42, 28, w, h)
            boxes = tiles(arena, n)
            fits = n <= ((w+4)//324)*((h+4)//204)
            self.assertEqual(len(boxes), n if fits else 0, (arena, n))
            for b in boxes:
                self.assertTrue(b.w >= 320 and b.h >= 200, (arena, n, b))
                self.assertTrue(arena.has(b.x, b.y) and arena.has(b.x+b.w-1, b.y+b.h-1))
            for a, b in combinations(boxes, 2):
                self.assertTrue(a.x+a.w+4 <= b.x or b.x+b.w+4 <= a.x or
                                a.y+a.h+4 <= b.y or b.y+b.h+4 <= a.y, (a, b))

    def test_top_bar(self):
        for width in range(640, 4097):
            buttons = [ui.overview(width), *ui.spaces(width), ui.palette(width), ui.shield(width)]
            self.assertEqual(len(buttons), 12)
            for a, b in zip(buttons, buttons[1:]):
                self.assertLessEqual(a.x+a.w, b.x)
                self.assertLessEqual(a.y+a.h, 28)


class Constellation(unittest.TestCase):
    def setUp(self):
        self.d = self.enterContext(Desktop(options(), 1560, 910))

    def test_focus_and_zoom(self):
        d = self.d
        desk = d.desk
        first = desk.bounds(CONDUIT), desk.bounds(FOLIO)
        d.key("l", meta=True)
        self.assertEqual(desk.front, FOLIO)
        self.assertEqual((desk.bounds(CONDUIT), desk.bounds(FOLIO)), first)
        d.key("left", meta=True)
        self.assertEqual(desk.front, CONDUIT)
        b = first[0]
        desk.place(CONDUIT, Rect(b.x+10, b.y, b.w, b.h))
        self.assertFalse(desk.tiling[0])
        d.key("t", ctrl=True, alt=True)
        self.assertEqual(desk.bounds(CONDUIT), b)
        d.key("f11")
        self.assertEqual(desk.paintable(), [CONDUIT])
        d.key("f11")
        self.assertEqual(len(desk.paintable()), 2)
        d.resize(640, 440)
        d.key("j", meta=True)
        self.assertEqual(desk.paintable(), [FOLIO])
        d.key("up", meta=True)
        self.assertEqual(desk.paintable(), [CONDUIT])
        d.key("k", meta=True, shift=True)
        self.assertEqual(desk.front, FOLIO)
        self.assertFalse(d.shell.panel)

    def test_overview(self):
        d = self.d
        d.key("9", ctrl=True, shift=True)
        self.assertEqual(d.desk.space, 8)
        self.assertEqual(d.desk.front, CONDUIT)
        d.key("tab", meta=True)
        self.assertEqual(d.shell.panel, "overview")
        d.scene().finish()
        b = overview(1560, 910)[0]
        d.pointer("down", b.x+8, b.y+9)
        self.assertEqual(d.desk.space, 0)
        self.assertEqual(d.desk.front, FOLIO)
        d.key("tab", meta=True)
        d.key("9")
        self.assertEqual(d.desk.front, CONDUIT)
        for k in "123456789":
            d.key(k, ctrl=True)
            self.assertEqual(d.desk.space, int(k)-1)
            d.scene().finish()

    def test_palette(self):
        d = self.d
        d.key("k", meta=True)
        d.text("fol")
        d.scene().finish()
        d.key("return")
        self.assertEqual(d.desk.front, FOLIO)
        self.assertFalse(d.console.line)
        d.key("k", ctrl=True, alt=True)
        d.text("> prism sysinfo")
        d.key("return")
        self.assertEqual(d.desk.front, CONDUIT)
        self.assertEqual(d.console.line, "prism sysinfo")
        self.assertFalse(d.console.busy)
        button = ui.palette(d.desk.width)
        d.pointer("down", button.x+3, button.y+1)
        d.text("> exit")
        d.key("return")
        self.assertEqual(d.console.line, "prism sysinfo")
        self.assertFalse(d.console.runtime.exit)
        d.key("k", meta=True)
        d.text("x\nexit")
        self.assertEqual(d.shell.query, "")
        d.key("f12")
        self.assertFalse(d.shell.panel)
        d.key("tab", meta=True)
        d.key("k", meta=True)
        self.assertTrue(d.desk.seat.xray)
        self.assertFalse(d.shell.panel)


if __name__ == "__main__":
    unittest.main(verbosity=2)

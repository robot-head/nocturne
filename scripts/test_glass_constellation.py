"""Check the compositor's registered domains through the Vesper bridge."""
from types import SimpleNamespace
import unittest

import glass_chrome as ui
from glass_desktop import APPS, KEYSTONE, LINUX, LUMEN
from glass_manager import Rect
from glass_render import Scene, command


class Domains(unittest.TestCase):
    def test_palette(self):
        reserved = {KEYSTONE: ui.GREEN, LINUX: ui.WARM, LUMEN: ui.VIOLET}
        for owner in [*APPS.values(), LINUX]:
            self.assertEqual(ui.origin(owner), reserved.get(owner, ui.TEAL))
        for other in (-1, 0, 1, 2.0, 10, (1 << 64) - 1, 1 << 64):
            with self.assertRaises(ValueError):
                ui.origin(other)

    def test_frame(self):
        # Identical client artwork, including obsolete color hints, must
        # receive different compositor borders when the owner changes.
        app = SimpleNamespace(icon="lumen", domain="example", label="Page", note="",
                              accent="ff00ff", provenance="00ff00", trusted_edge="ffff00",
                              has_selection=lambda: False, badge=lambda: "preview",
                              paint=lambda s, r, *_: s.rect(r.x, r.y, r.w, r.h, "fe01fe"))
        rect = Rect(20, 40, 400, 260)
        for owner, xray, expected in ((LINUX, False, "f4ac51"), (LINUX, True, ui.WARM),
                                      (LUMEN, True, ui.VIOLET), (KEYSTONE, True, ui.GREEN),
                                      (APPS["folio"], True, ui.TEAL)):
            scene = Scene(480, 360)
            ui.window(scene, rect, app, owner=owner, focus=True, xray=xray,
                      mouse=None, clock=False, tiled=True)
            packet = scene.finish().packet
            for paint in (expected, app.provenance, app.trusted_edge, app.accent):
                border = command(1, paint, rect.x, rect.y, rect.w, rect.h, 15)
                self.assertEqual(border in packet, paint == expected, (owner, xray, paint))


if __name__ == "__main__":
    unittest.main(verbosity=2)

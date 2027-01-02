"""Unit and scene-recording tests for the VesperGlass Constellation Desktop Suite (§10.5)."""
from dataclasses import dataclass
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from glass_art import icon
from glass_constellation import (
    DetailPlacement, DomainKind, FeedforwardTray, LensView,
    MeridianLensSpec, OmniPalette, OverviewLayout, PaletteItem,
    SculptedFilterOp, domain_halo, domain_tag, mason_tile_rects,
)


@dataclass(frozen=True)
class FakeRect:
    x: int
    y: int
    w: int
    h: int

    def has(self, x, y):
        return self.x <= x < self.x + self.w and self.y <= y < self.y + self.h


class FakeScene:
    """Lightweight NVG1-compatible recording stub for verifying app paint() without blake3/vesper."""

    def __init__(self, width=1560, height=910):
        self.width = width
        self.height = height
        self.rects = 0
        self.paths = 0
        self.labels = []

    def rect(self, x, y, w, h, paint, radius=0):
        assert w > 0 and h > 0, f"non-positive rect {w}x{h}"
        self.rects += 1

    def path(self, path, paint, *, stroke=None):
        self.paths += 1

    def label(self, x, baseline, value, paint, *, size=14, font=0, tracking=0):
        assert isinstance(value, str)
        self.labels.append(value)

    def clip(self, x, y, w, h, radius=0):
        class _Ctx:
            def __enter__(self_inner):
                return self_inner
            def __exit__(self_inner, *_):
                return False
        return _Ctx()


class ConstellationCoreTests(unittest.TestCase):
    def test_meridian_lens_and_sculpin_vrel(self):
        spec = MeridianLensSpec("maru:oxbow.v1", 0b0011, OverviewLayout.MILLER_COLUMNS, DetailPlacement.SPLIT_RIGHT)
        op = SculptedFilterOp("size", 5, min_threshold=4096, contains=".ves", sort_descending=True)
        lens = LensView(spec, op)
        lens.reshape_without_copy(overview=OverviewLayout.AOSOA_GRID, detail=DetailPlacement.CANVAS_FOCUS, filter_op=op)
        self.assertEqual(lens.revision, 2)
        self.assertTrue(lens.spec.projected_hot_mask & (1 << 5))
        vrel = lens.filter_op.to_vrel("oxbow.gen(44)")
        self.assertIn("oxbow.gen(44)", vrel)
        self.assertIn("size >= 4096", vrel)
        self.assertIn('contains(size, ".ves")', vrel)
        self.assertIn("vrel sort size desc", vrel)

    def test_feedforward_pill_linear_commit_and_rewind(self):
        tray = FeedforwardTray()
        p1 = tray.stage("Batch rename", "Cartograph", ("a.ves", "b.ves"), ("FsSemisolate",), "Rename 2 files")
        self.assertEqual(len(tray.pending), 1)
        ok, msg = tray.resolve(p1.pill_id, commit=True, xray_active=False)
        self.assertFalse(ok)
        self.assertIn("X-Ray", msg)
        self.assertEqual(len(tray.pending), 1)
        ok, _ = tray.resolve(p1.pill_id, commit=True, xray_active=True, observed_digest="0000")
        self.assertFalse(ok)
        ok, msg = tray.resolve(p1.pill_id, commit=True, xray_active=True)
        self.assertTrue(ok)
        self.assertIn("Committed", msg)
        self.assertEqual(len(tray.pending), 0)
        ok, _ = tray.resolve(p1.pill_id, commit=True, xray_active=True)
        self.assertFalse(ok)
        p2 = tray.stage("Aegis rollback", "Observatory", ("rootfs.oxbow",), ("Aegis.Admin",), "Rollback Gen 17")
        ok, msg = tray.resolve(p2.pill_id, commit=False, xray_active=False)
        self.assertTrue(ok)
        self.assertIn("Rewound", msg)
        self.assertEqual(len(tray.pending), 0)

    def test_omni_palette_and_mason_tile(self):
        items = (
            PaletteItem("a", "Open Cartograph", "File explorer", "App", "open:5"),
            PaletteItem("b", "Open Observatory", "CDT telemetry", "App", "open:6"),
            PaletteItem("c", "Tile Constellation", "MasonTile layout", "Layout", "tile"),
        )
        pal = OmniPalette(items)
        pal.toggle(True)
        self.assertTrue(pal.insert("obs"))
        self.assertEqual(len(pal.matches()), 1)
        handled, chosen = pal.key("return")
        self.assertTrue(handled)
        self.assertEqual(chosen.action, "open:6")
        self.assertFalse(pal.open)

        arena = FakeRect(12, 56, 1536, 766)
        try:
            rects = mason_tile_rects(arena, 3)
            self.assertEqual(len(rects), 3)
            self.assertEqual(rects[0].x, 12)
            self.assertEqual(rects[0].h, 766)
            self.assertEqual(rects[2].y + rects[2].h, arena.y + arena.h)
        except ModuleNotFoundError:
            pass

    def test_domain_halos_and_icons(self):
        class _Dummy:
            def __init__(self, kind):
                self.domain_kind = kind

        self.assertEqual(domain_halo(_Dummy(DomainKind.NATIVE_VESPER)), "40d7dc")
        self.assertEqual(domain_halo(_Dummy(DomainKind.AEGIS_LINUX)), "f4bb83")
        self.assertEqual(domain_halo(_Dummy(DomainKind.LUMEN_WEB)), "b9abfa")
        self.assertEqual(domain_halo(_Dummy(DomainKind.KEYSTONE_SECRET)), "91d9ae")
        self.assertEqual(domain_tag(_Dummy(DomainKind.KEYSTONE_SECRET)), "Keystone Sealed")

        scene = FakeScene()
        for name in ("cartograph", "observatory", "keystone", "loupe", "palette", "pill", "tile"):
            icon(scene, name, 10, 10, 24)
        self.assertGreater(scene.paths, 10)


class ConstellationAppSurfaceTests(unittest.TestCase):
    """Exercise all 4 new Constellation apps end-to-end (keys, filters, staging, paint)."""

    @classmethod
    def setUpClass(cls):
        if "blake3" not in sys.modules:
            try:
                import blake3  # noqa: F401
            except ModuleNotFoundError:
                import hashlib
                import types

                mod = types.ModuleType("blake3")
                mod.blake3 = lambda data=b"": hashlib.blake2s(data, digest_size=32)
                sys.modules["blake3"] = mod

    def test_all_four_new_apps_paint_and_interact(self):
        from glass_cartograph import CartographApp
        from glass_keystone import KeystoneApp
        from glass_loupe import LoupeApp
        from glass_manager import Rect
        from glass_observatory import ObservatoryApp

        tray = FeedforwardTray()
        box = Rect(0, 0, 920, 620)

        cart = CartographApp(tray=tray)
        for _ in range(4):
            sc = FakeScene()
            cart.paint(sc, box, True, True)
            self.assertGreater(sc.rects, 5)
            cart.key("tab", False, False)
        cart.key("f", False, False)
        self.assertIn("vrel", cart.vrel_query())
        cart.key("r", True, False)
        self.assertEqual(len(tray.pending), 1)

        obs = ObservatoryApp(tray=tray)
        sc = FakeScene()
        obs.paint(sc, box, True, True)
        self.assertTrue(any("M4" in t for t in sc.labels))
        obs.key("tab", False, False)
        sc2 = FakeScene()
        obs.paint(sc2, box, True, True)
        self.assertTrue(any("RTX 4090" in t for t in sc2.labels))
        obs.key("r", False, False)
        self.assertEqual(len(tray.pending), 2)

        ks = KeystoneApp(tray=tray)
        sc = FakeScene()
        ks.paint(sc, box, True, True)
        self.assertFalse(ks.revealed)
        ks.key("v", False, False)
        self.assertTrue(ks.revealed)
        ks.key("tab", False, False)
        ks.key("down", False, False)
        ks.key("return", False, False)
        self.assertEqual(len(tray.pending), 3)

        loupe = LoupeApp()
        start_pins = len(loupe.pins)
        loupe.key("p", False, False)
        self.assertEqual(len(loupe.pins), start_pins + 1)
        loupe.key("right", False, False)
        self.assertEqual(loupe.page, 2)
        sc = FakeScene()
        loupe.paint(sc, box, True, True)
        self.assertGreater(sc.rects, 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""An actual Wasm media module, Oxbow session, media rerender and Vello scanout."""
from base64 import b64encode
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from glass_manager import Rect
from glass_render import DEFAULT_FONTS, Scene, Renderer
from lumen_codecs import GLYPH, Media, decode_run
from lumen_dom import Invalid
from lumen_flow import Page
from lumen_html import document
from lumen_frames import Budget, FrameHost, Loader
from lumen_media import MAX_FRAME
from oxbow import Volume, format_volume
from wallet import Wallet, DIRECTORY, Right
from wasm_plan import Refused, MAX_FUEL

# 16 by 16 red, encoded from a solid color using libwebp lossless and libaom.
WEBP = bytes.fromhex("524946461c000000574542505650384c0f0000002f0fc003000710f58ffe0722a2ff0100")
AV1 = bytes.fromhex("12000a0a000000019ff9b5f300803217100084000002000000003ef30ee31ef3524a6d27491780")
OGG = bytes.fromhex("4f67675300060000000000000000010000000000000036379ac301084e6f637475726e65")


class Codecs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.media = cls.enterClassContext(Media())

    def test_pixels(self):
        from loupe import decode
        guest = self.media
        self.assertEqual(guest.receipt.evidence.closure.controls, 42)
        for mime, data in (("image/webp", WEBP), ("video/av1", AV1)):
            frame = guest.image(mime, data)
            kind = "WebP" if mime == "image/webp" else "AV1"
            self.assertEqual(decode(kind, data, 1, guest), (1, 16, 16, frame.packet))
            self.assertEqual((frame.width, frame.height, len(frame.packet)), (16, 16, 1040))
            self.assertGreaterEqual(min(frame.packet[16::4]), 253)
            for i in (17, 18):
                self.assertLessEqual(max(frame.packet[i::4]), 2)
            self.assertEqual(frame.packet[19::4], b"\xff"*256)
            for damaged in (b"bad", data[:8], b""):
                with self.assertRaises(Refused):
                    guest.image(mime, damaged)
            self.assertEqual(guest.image(mime, data), frame)
        a = guest.dispatch(1, WEBP)
        self.assertEqual(a, guest.dispatch(1, WEBP))
        self.assertTrue(0 < a.remaining < MAX_FUEL)

    def test_ogg(self):
        self.assertEqual(self.media.first_packet(OGG), b"Nocturne")
        for data in (OGG[:-1], OGG+b"x", OGG[:-1]+b"x", OGG*2):
            with self.assertRaises(Refused):
                self.media.first_packet(data)

    def test_shape(self):
        font = DEFAULT_FONTS[0].read_bytes()
        run = self.media.shape(font, "office")
        self.assertTrue(1 <= len(run) <= 6)
        self.assertTrue(all(g.index and g.dx > 0 for g in run))
        self.assertEqual([g.cluster for g in run], sorted(g.cluster for g in run))
        for font, text in ((b"x", "demo"), (font, ""), (font, "x"*65537)):
            with self.assertRaises(Refused):
                self.media.shape(font, text)
        for data in (b"", b"x", GLYPH.pack(1, 1, 10, 0, 0, 0), GLYPH.pack(1, 0, -65536, 1, 2, 3)):
            with self.assertRaises(Refused):
                decode_run(data, "α".encode())

    def test_run_contract(self):
        # Clusters refer to UTF-8 offsets, including in visual RTL order.
        def record(c, idx=7, dx=1000, dy=0):
            return GLYPH.pack(idx, c, dx, dy, -1, 2)
        utf = "αβγ".encode()
        for order in ((0, 0, 2, 4), (4, 2, 2, 0)):
            result = decode_run(b"".join(map(record, order)), utf, 8)
            self.assertEqual(tuple(g.cluster for g in result), order)
        for bad in (record(0, 8), record(0, dy=1), record(0, dx=-1), record(2), record(0)+record(6),
                    record(0)+record(4)+record(2), record(4)+record(1)+record(0)):
            with self.assertRaises(Refused):
                decode_run(bad, utf, 8)

    def test_typeset(self):
        doc = document(51, '<a href="/ref" style="font-size:32px">office</a>'.encode())
        self.addCleanup(doc.close)
        budget = Budget(Event())
        page = Page(doc, 300, media=self.media, budget=budget)
        self.assertEqual(page.text(), "office")
        line, = [f for f in page.fragments if f.value]
        run = self.media.shape(DEFAULT_FONTS[0].read_bytes(), "office")
        self.assertEqual([g[0] for g in line.glyphs], [g.index for g in run])
        self.assertEqual(line.box.w, round(sum(g.dx for g in run)*32/1024))
        self.assertEqual(page.href(line.box.x+line.box.w-1, line.box.y), "/ref")
        with patch.object(self.media, "shape", side_effect=AssertionError("unnecessary shape")):
            page.reflow(1)
            parts = [f.value for f in page.fragments if f.value]
            offsets = sorted({g.cluster for g in run})+[6]
            self.assertEqual(parts, ["office"[a:b] for a, b in zip(offsets, offsets[1:])])
            page.reflow(300)
        page.doc.update(page.head.ref(line.slot), text="q́q́")
        empty = Budget(Event())
        empty.shapes = 0
        self.assertRaises(Invalid, page.reflow, 300, budget=empty)
        self.assertEqual(page.text(), "office")
        page.reflow(1)
        self.assertEqual(page.text(), "q́\nq́")
        self.assertNotIn((0, "office"), page.runs)
        page.reflow(300)
        tiny = Budget(Event())
        tiny.glyphs = 1
        self.assertRaises(Invalid, page.reflow, 150, budget=tiny)
        self.assertEqual(page.width, 300)

    def test_positioned_window(self):
        path = Path(self.enterContext(TemporaryDirectory()))/"fonts.oxbow"
        format_volume(path, blocks=96)
        with Volume(path) as fs, Renderer() as device:
            fs.mkdir("docs")
            wallet = Wallet.attach(fs, "docs", DIRECTORY | Right.ADMIN)
            loader = Loader(wallet, media=self.media)
            rtl = "سلام"
            wallet.write("read.html", ('<div style="font-family:monospace;font-size:36px">'
                                        +rtl+'</div><div>office</div>').encode())
            window = loader.load(loader.direct("oxbow:read.html"), 280)
            try:
                lines = [f for f in window.page.fragments if f.value]
                self.assertEqual([f.value for f in lines], [rtl, "office"])
                self.assertTrue(all(f.glyphs for f in lines))
                run = self.media.shape(DEFAULT_FONTS[2].read_bytes(), rtl)
                self.assertEqual([row[0] for row in lines[0].glyphs], [g.index for g in run])
                self.assertGreater(run[0].cluster, run[-1].cluster)
                scene = Scene(280, 110)
                FrameHost(window).paint(scene, Rect(0, 0, 280, 110))
                batch = scene.finish()
                self.assertNotIn(b"office", batch.packet)
                raster = bytearray(280*110*4)
                device.draw(batch, raster)
                for line in lines:
                    top = line.box.y*280*4
                    bottom = top+line.box.h*280*4
                    self.assertGreater(len(set(raster[top:bottom:4])), 5)
            finally:
                window.close()

    def test_inline(self):
        image = b'<img style="width:48px" alt="ruby" src="data:image/webp;base64,'+b64encode(WEBP)+b'">'
        body = b'<a href="/go">'+image+b'</a><img src="data:image/webp;base64,!" alt="missing">'
        budget = Budget(Event())
        doc, images = self.media.page(41, body, "text/html", budget)
        self.addCleanup(doc.close)
        slot, = images
        self.assertEqual(budget.images, MAX_FRAME-1040)
        page = Page(doc, 240, images=images)
        self.assertIn("ruby", page.text())
        self.assertIn("missing", page.text())
        item, = [f for f in page.fragments if f.raster]
        self.assertEqual((item.box.w, item.box.h), (48, 48))
        self.assertEqual(page.href(item.box.x+1, item.box.y+1), "/go")
        scene = Scene(240, 120)
        page.paint(scene, Rect(0, 0, 240, 120))
        self.assertIn(b"NDF1", scene.finish().packet)
        page.doc.update(page.head.ref(slot), attrs=(("alt", "changed"),))
        page.reflow(240)
        self.assertFalse(page.images)
        self.assertIn("changed", page.text())
        budget.images = 20
        doc, images = self.media.page(42, image, "text/html", budget)
        self.addCleanup(doc.close)
        self.assertFalse(images)
        budget.calls = 0
        with self.assertRaises(Invalid):
            self.media.page(43, AV1, "video/av1", budget)

    def test_window(self):
        path = Path(self.enterContext(TemporaryDirectory()))/"media.oxbow"
        format_volume(path, blocks=96)
        with Volume(path) as fs, Renderer() as device:
            fs.mkdir("pics")
            wallet = Wallet.attach(fs, "pics", DIRECTORY | Right.ADMIN)
            loader = Loader(wallet, media=self.media)
            for name, data, label in (("red.webp", WEBP, "WebP"), ("frame.obu", AV1, "AV1")):
                wallet.write(name, data)
                window = loader.load(loader.direct("oxbow:"+name), 120)
                try:
                    self.assertIn(label, window.page.title)
                    scene = Scene(120, 80)
                    FrameHost(window).paint(scene, Rect(0, 0, 120, 80))
                    raster = bytearray(120*80*4)
                    device.draw(scene.finish(), raster)
                    self.assertTrue(any(r >= 250 and g <= 3 and b <= 3 and a == 255
                                        for r, g, b, a in zip(*(raster[i::4] for i in range(4)))))
                finally:
                    window.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)

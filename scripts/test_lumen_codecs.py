"""An actual Wasm media module, Oxbow session, media rerender and Vello scanout."""
from base64 import b64encode
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from glass_manager import Rect
from glass_render import DEFAULT_FONTS, Scene, Renderer
from lumen_codecs import GLYPH, Media, decode_run
from lumen_dom import Invalid
from lumen_flow import Page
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
        guest = self.media
        self.assertEqual(guest.receipt.evidence.closure.controls, 42)
        for mime, data in (("image/webp", WEBP), ("video/av1", AV1)):
            frame = guest.image(mime, data)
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

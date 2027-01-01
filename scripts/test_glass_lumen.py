"""End-to-end navigation from an input event through Vello and the Vesper seat."""
import unittest

from glass_desktop import Desktop, LUMEN, Presenter
from glass_lumen import LumenApp
from lumen_origin import Denied
from test_glass_desktop import options
from test_lumen_frames import local
from wallet import Wallet
from workspace_doc import Document


class Client(unittest.TestCase):
    def open(self, args):
        self.desktop = self.enterContext(Desktop(args, 940, 620))
        self.app = self.desktop.apps[LUMEN]
        self.browser = self.app.browser
        self.desktop.scene()
        self.assertEqual(self.desktop.desk.front, LUMEN)
        return self.desktop

    def click(self, x, y):
        for phase in ("down", "up"):
            self.desktop.pointer(phase, x, y)

    def finish(self):
        self.browser.future.result(60)
        self.desktop.tick()
        self.desktop.scene()

    def test_local(self):
        config = options()
        config.url = "lumen:home"
        d = self.open(config)
        app, b = self.app, self.browser
        self.assertIn("Lumen", d.facts()["browser"])
        self.click(app.view.x+64, app.view.y+318)
        self.finish()
        self.assertEqual(b.root.address, "lumen:origins")
        d.key("left", alt=True)
        self.finish()
        self.assertEqual(b.root.address, "lumen:home")
        d.key("right", alt=True)
        self.finish()
        d.key("l", ctrl=True)
        self.assertEqual(app.selection(app.version()), "lumen:origins")
        self.assertFalse(app.paste(Document("a\nb")))
        d.text("lumen:layout")
        self.assertEqual(app.url, "lumen:layout")
        d.key("return")
        self.finish()
        self.assertEqual(b.root.address, "lumen:layout")
        d.key("a", ctrl=True)
        self.assertIn("From text to tiles", app.selection(app.version()))
        d.key("escape")
        self.assertFalse(app.has_selection())
        d.key("end")
        self.assertTrue(b.root.scroll)
        d.key("home")
        self.assertEqual(b.root.scroll, 0)
        d.resize(640, 440)
        self.assertTrue(d.scene().finish().submitted)
        d.key("l", ctrl=True)
        d.text("https://other.example/")
        d.key("return")
        self.assertIsNone(b.future)
        self.assertEqual(b.root.address, "lumen:layout")

    def test_approval(self):
        server = {}
        src, requests = self.enterContext(local(server))
        dst, connections = self.enterContext(local({"/once?x=42": ("<p>After</p>", {})}))
        server["/"] = (f'<a href="{dst}/once?x=42">Follow</a>', {})
        config = options()
        config.url, config.local_origin = src, [src, dst]
        with self.assertRaises(Denied):
            LumenApp(Wallet(), config)
        d = self.open(config)
        b = self.browser
        def ask():
            v = self.app.view
            self.click(v.x+5, v.y+5)
            self.assertTrue(b.pending)
            d.key("f12")
            self.assertTrue(d.desk.seat.xray)
            self.assertFalse(d.desk.seat.inject(LUMEN, d.desk.seat.focus))
            self.assertIn(b"/once?x=42", d.scene().finish().packet)
        ask()
        stale = d.review_frame
        d.key("return", ctrl=True)
        self.assertTrue(b.pending)
        d.key("escape")
        self.assertFalse(b.pending)
        self.assertFalse(connections)
        ask()
        d.presented(stale)
        self.assertIsNone(d.visible_review)
        d.key("return", ctrl=True)
        self.assertTrue(b.pending)
        self.assertFalse(connections)
        with Presenter() as output:
            frames = []
            self.assertIsNotNone(output.present(d, lambda buf: frames.append(len(buf))))
            self.assertEqual(frames, [940*620*4])
            self.assertEqual(d.visible_review, d.review())
        d.key("return", ctrl=True)
        self.assertFalse(d.desk.seat.xray)
        self.assertFalse(b.pending)
        self.finish()
        self.assertEqual(b.root.origin, dst)
        self.assertEqual((requests, connections), (["/"], ["/once?x=42"]))
        self.assertEqual(b.root.page.text(), "After")
        d.key("return", ctrl=True)
        self.assertFalse(b.busy)

    def test_no_truncation(self):
        pages = {}
        a, _ = self.enterContext(local(pages))
        b, log = self.enterContext(local({}))
        pages["/"] = (f'<a href="{b}/'+"a"*4096+'">Go</a>', {})
        args = options()
        args.local_origin, args.url = [a, b], a
        d = self.open(args)
        v = self.app.view
        self.click(v.x+5, v.y+5)
        d.key("f12")
        self.assertIn(b"Approval is disabled", d.scene().finish().packet)
        self.assertIsNone(d.review_frame)
        d.key("return", ctrl=True)
        self.assertTrue(self.browser.pending)
        self.assertFalse(log)


if __name__ == "__main__":
    unittest.main(verbosity=2)

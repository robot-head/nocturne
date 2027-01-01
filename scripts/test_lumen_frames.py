from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import rendezvous

from glass_manager import Rect
from glass_render import Scene
from lumen_frames import FrameHost, Loader
from lumen_network import Broker
from lumen_origin import Authority, Denied, FRAME, Rule
from oxbow import Volume, format_volume
from test_lumen_network import Site, site
from wallet import DIRECTORY, Right, Wallet


def local(pages):
    class Server(Site):
        def do_GET(self):
            self.server.log.append(self.path)
            body, headers = pages.get(self.path, ("missing", {}))
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body.encode())))
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body.encode())
    return site(handler=Server)


class Frames(unittest.TestCase):
    def setUp(self):
        home, child = {}, {}
        a, self.parents = self.enterContext(local(home))
        b, self.children = self.enterContext(local(child))
        self.a, self.b = a, b
        home["/"] = (f'<p style="margin:0;height:60px">Parent</p><iframe src="{b}/child" '
                     'height="96"></iframe><div style="height:300px">Below</div>', {})
        home["/recursive"] = ('<iframe src="/recursive"></iframe>', {})
        home["/drop"] = (f'<iframe src="{b}/child"></iframe>', {"Content-Security-Policy": "frame-src 'self'"})
        home["/denied"] = (f'<iframe src="{b}/denied"></iframe>', {})
        home["/ancestor"] = (f'<iframe src="{b}/parent"></iframe>', {})
        child["/child"] = ('<a href="/next">PRIVATE CHILD</a><p>content</p>', {})
        child["/denied"] = ("Frame", {"X-Frame-Options": "DENY"})
        child["/parent"] = ("Frame", {"Content-Security-Policy": "frame-ancestors 'self'"})
        child["/next"] = ("Second", {})
        self.loader = self.make_loader()

    def make_loader(self, grant=True, trusted_path=None):
        urls = ["/child", "/denied", "/parent"] if grant else []
        policy = Authority(local=[self.a, self.b], trusted_path=trusted_path,
                           rules=[Rule.exact(self.a, self.b+t, FRAME) for t in urls])
        return Loader(Wallet(Right(0)), Broker(policy))

    def open(self, path="/", loader=None):
        loader = loader or self.loader
        root = loader.load(loader.direct(self.a+path), 250)
        self.addCleanup(root.close)
        return root

    def test_graft(self):
        root = self.open()
        host = FrameHost(root)
        self.assertEqual(self.children, ["/child"])
        child, = root.children.values()
        self.assertNotEqual(root.session.arena, child.session.arena)
        self.assertNotEqual(root.owner, child.owner)
        self.assertNotIn("PRIVATE CHILD", root.page.text())
        self.assertIn("PRIVATE CHILD", child.page.text())
        scene = Scene(300, 200)
        tx = host.paint(scene, Rect(8, 8, 250, 120))
        self.assertEqual([r.owner for r in tx.paint], [root.owner, child.owner])
        self.assertEqual((tx.paint[1].height, tx.paint[1].y), (60, 60))
        self.assertIn(b"PRIVATE CHILD", scene.finish().packet)
        self.assertEqual(host.pick(250, 120, 1, 57)[0].site.owner, root.owner)
        view, href = host.pick(250, 120, 2, 63)
        self.assertEqual((view.site.origin, href), (self.b, "/next"))
        next_page = self.loader.load(self.loader.follow(child, href), 200)
        self.addCleanup(next_page.close)
        self.assertEqual(next_page.page.text(), "Second")
        root.seek(80, 120)
        tx, _ = host.scene(167, 120)
        self.assertEqual((tx.paint[1].y, tx.paint[1].height, tx.paint[1].width), (0, 76, 167))
        self.assertEqual(host.pick(167, 120, 3, 80)[0].site.owner, root.owner)
        root.close()
        with self.assertRaises(Denied):
            self.loader.follow(child, "/next")
        next_page.authority.live(next_page.session)
        next_page.close()
        self.assertFalse(self.loader.broker.policy._active)

    def test_first_projection_precedes_the_navigation_clock(self):
        project = rendezvous.project
        elapsed = 0

        def cold(protocol):
            nonlocal elapsed
            elapsed = 60
            return project(protocol)

        with patch("lumen_frames.monotonic", side_effect=lambda: elapsed), \
             patch("rendezvous.project", side_effect=cold):
            loader = self.make_loader()
            self.assertEqual(elapsed, 60)
            self.assertTrue(self.open(loader=loader).children)

    def test_denial_and_ancestry(self):
        for path in ("/recursive", "/drop"):
            self.assertFalse(self.open(path).children)
        self.assertFalse(self.open(loader=self.make_loader(False)).children)
        self.assertFalse(self.children)
        for path in ("/denied", "/ancestor"):
            root = self.open(path)
            self.assertFalse(root.children)
            scene = Scene(300, 220)
            FrameHost(root).paint(scene, Rect(1, 1, 280, 200))
            self.assertIn(b"Frame unavailable", scene.finish().packet)
        self.assertEqual(self.children, ["/denied", "/parent"])

    def test_intent(self):
        activated = set()
        def take(surface, tag):
            if (surface, tag) not in activated:
                return False
            activated.remove((surface, tag))
            return True
        loader = self.make_loader(False, take)
        root = self.open(loader=loader)
        for href in ("javascript:void(0)", "oxbow:notes", "lumen:home", "file:///path", "other\n"):
            with self.assertRaises(Denied):
                loader.follow(root, href)
        with self.assertRaises(Denied):
            loader.load(loader.follow(root, self.b+"/next"), 100)
        self.assertFalse(self.children)
        route = loader.follow(root, self.b+"/next")
        self.assertTrue(route.needs_intent)
        q = route.request
        activated.add((q.session.surface, q.tag))
        action = loader.broker.policy.confirm(q)
        dest = loader.load(route, 200, action=action)
        self.addCleanup(dest.close)
        self.assertEqual(dest.origin, self.b)
        with self.assertRaises(Denied):
            loader.load(route, 200, action=action)
        self.assertEqual(self.children, ["/next"])

    def test_field_guide(self):
        loader = Loader(Wallet(Right(0)))
        home = loader.load(loader.direct("lumen:home"), 980)
        self.addCleanup(home.close)
        self.assertEqual(home.page.title, "Nocturne field guide")
        self.assertEqual(len([f for f in home.page.fragments if f.mark]), 1)
        links = {r.attr("href") for r in home.page.head.rows if r.tag == "a"}
        self.assertEqual(links, {"lumen:layout", "lumen:origins", "lumen:workspace"})
        host = FrameHost(home)
        scene = Scene(980, 600)
        host.paint(scene, Rect(0, 0, 980, 600))
        layout = scene.finish()
        self.assertGreater(layout.submitted, 100)
        self.assertIn(b"Nocturne field guide", layout.packet)
        self.assertEqual(host.pick(980, 600, 80, 310)[1], "lumen:origins")
        host.scene(420, 480)
        self.assertFalse(any(f.mark for f in home.page.fragments))
        self.assertGreater(home.page.height, 600)
        self.assertEqual(host.pick(420, 480, 30, 420)[1], "lumen:layout")
        for link in links:
            node = loader.load(loader.follow(home, link), 420)
            self.addCleanup(node.close)
            self.assertTrue(node.page.title)
            self.assertTrue(node.page.text())
            self.assertIn("lumen:home", [r.attr("href") for r in node.page.head.rows])
        self.assertFalse(self.parents)
        self.assertFalse(self.children)

    def test_local_read_only(self):
        file = Path(self.enterContext(TemporaryDirectory()))/"local.oxbow"
        format_volume(file, blocks=96)
        fs = self.enterContext(Volume(file))
        fs.mkdir("home")
        wallet = Wallet.attach(fs, "home", DIRECTORY)
        wallet.write("doc.html", b'<p>Hello</p><iframe src="http://127.0.0.1/"></iframe>')
        loader = Loader(wallet)
        view = loader.load(loader.direct("oxbow:doc.html"), 140)
        self.addCleanup(view.close)
        self.assertEqual(view.page.text(), "Hello")
        self.assertFalse(view.children)
        with self.assertRaises(PermissionError):
            loader._reader.write("doc.html", b"")
        with self.assertRaises(ValueError):
            loader.direct("oxbow:../other")
        with self.assertRaises(Denied):
            self.loader.direct("oxbow:doc.html")
        cancel = Event()
        cancel.set()
        with self.assertRaises(Denied):
            self.loader.load(self.loader.direct(self.a), 200, cancel=cancel)
        self.assertFalse(self.parents)


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Checks use temporary volumes and explicit IPv4 loopback grants only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lumen_agent import browse, dry_run
from lumen_network import Broker
from lumen_origin import Authority, Denied
from oxbow import Volume, format_volume
from semisolate import Layer
from test_identity import invoke
from test_lumen_frames import local
from wallet import DIRECTORY, RO, Right, Wallet


class Agent(unittest.TestCase):
    def test_guide(self):
        page = json.loads(invoke("lumen", "--json"))
        self.assertEqual(page["origin"], "lumen:built-in")
        self.assertIs(page["untrusted"], True)
        self.assertEqual([item["number"] for item in page["links"]], [1, 2, 3])
        self.assertIn(b"Origin boundaries", invoke("lumen", "--follow", "1"))
        invoke("lumen", "--follow", "4", status=1)
        invoke("lumen", "--follow", "0", status=1)
        invoke("lumen", "--follow", "-4", status=1)
        invoke("lumen", "--write", status=2)

    def test_dry(self):
        path = Path(self.enterContext(TemporaryDirectory()))/"scratch.oxbow"
        format_volume(path, blocks=96)
        with Volume(path) as fs:
            fs.mkdir("notes")
            wallet = Wallet.attach(fs, "notes", DIRECTORY | Right.ADMIN)
            wallet.write("a.html", b'<a href="#test">jump</a><p id="test">demo</p>')
            with dry_run(wallet) as snap:
                self.assertEqual(snap.rights, RO)
                self.assertIsInstance(snap._cwd.image, Layer)
                with self.assertRaises(PermissionError):
                    snap.write("a.html", b"lost")
                wallet.write("b.html", b"private")
                with self.assertRaises(FileNotFoundError):
                    snap.read("b.html")
            self.assertFalse(fs._leases)
            wallet.write("b.html", b'<a href="oxbow:a.html">other</a>')
            with self.assertRaises(Denied):
                browse(wallet, Broker(Authority()), "oxbow:b.html", [1])
            self.assertFalse(fs._leases)
        args = ("--image", path, "--cwd", "notes")
        before = path.read_bytes()
        self.assertIn(b"demo", invoke("lumen", *args, "oxbow:a.html", "--follow", "1"))
        invoke("lumen", *args, "oxbow:../a.html", status=1)
        invoke("lumen", "oxbow:a.html", status=1)
        self.assertEqual(path.read_bytes(), before)

    def test_exact_action(self):
        src, dst = {}, {}
        first, parents = self.enterContext(local(src))
        second, children = self.enterContext(local(dst))
        src["/"] = ('<a style="display:none" href="/hidden">hidden</a>'
                    '<a href="/step">Read <b>details</b></a>'
                    f'<iframe src="{second}/child"></iframe>', {})
        src["/step"] = (f'<a href="{second}/end?q=A">Proceed</a>', {})
        dst["/child"] = ('<a href="/secret">Child</a>', {})
        dst["/end?q=A"] = ('<title>Done</title><p>\x1b[0mResult\u202e</p>', {})
        args = ("--local-origin", first, "--local-origin", second, first)
        result = json.loads(invoke("lumen", *args, "--allow-frame", first, second+"/child", "--json"))
        self.assertNotIn("Child", result["text"])
        self.assertEqual(len(result["links"]), 1)
        self.assertEqual(children, ["/child"])
        children.clear()
        args += ("--follow", "1", "--follow", "1")
        for rule in ((), ("--allow-action", first, second+"/end?q=B"),
                     ("--allow-frame", first, second+"/end?q=A")):
            self.assertEqual(invoke("lumen", *args, *rule, status=1), b"")
            self.assertFalse(children)
            self.assertEqual(parents[-2:], ["/", "/step"])
        result = json.loads(invoke("lumen", *args, "--allow-action", first, second+"/end?q=A", "--json"))
        self.assertEqual((result["origin"], result["title"]), (second, "Done"))
        self.assertNotIn("q=A", str(result))
        self.assertIn("Result", result["text"])
        self.assertNotIn("\x1b", result["text"])
        self.assertNotIn("\u202e", result["text"])
        self.assertEqual(children, ["/end?q=A"])

    def test_limits(self):
        origin, log = self.enterContext(local({"/": ('<a href="/other">Next</a>', {})}))
        authority = Authority(local=[origin])
        broker = Broker(authority)
        wallet = Wallet(Right.NETWORK)
        for w, steps in ((Wallet(), []), (wallet, [1]*33), (wallet, [2])):
            with self.assertRaises(Denied):
                browse(w, broker, origin, steps)
        self.assertEqual(log, ["/"])
        self.assertFalse(authority._active)
        self.assertFalse(authority._pending)


if __name__ == "__main__":
    unittest.main(verbosity=2)

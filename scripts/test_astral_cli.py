from pathlib import Path
import json
from tempfile import TemporaryDirectory
import unittest

from oxbow import Volume, format_volume
from test_astral_manifest import source, tree
from test_identity import invoke


class StoreCLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.ring = cls.root/"keys"
        cls.ring.mkdir(mode=0o700)
        vault = ("prism", "--vault", cls.ring, "vault", "--key=builder")
        invoke(*vault, "--action=create")
        cls.public = cls.root/"public.npb"
        cls.public.write_bytes(invoke(*vault, "--action=public"))
        cls.sign = ("astral", "pack", "--vault", cls.ring, "--key=builder")

    def setUp(self):
        self.work = Path(self.enterContext(TemporaryDirectory()))
        self.store = self.work/"private"
        invoke("astral", "init", self.store, "--publisher", self.public)
        self.args = ("--store", self.store)

    def command(self, *args, **kwargs):
        return invoke("prism", *self.args, "astral", *args, **kwargs)

    def test_install(self):
        directory = self.work/"src"
        directory.mkdir()
        for name, _, data in source("conf", payload=[("sample", 1, b"config")]):
            (directory/name).write_bytes(data)
        packed = invoke(*self.sign, "--source", directory)
        self.assertEqual(invoke("prism", "astral", "import", data=packed, status=2), b"")
        info = json.loads(self.command("import", data=packed))
        self.assertEqual((info["generation"], info["added"]), (1, True))
        self.assertFalse(json.loads(self.command("import", data=packed))["added"])
        self.assertEqual(json.loads(self.command("list"))["name"], "@os/conf")
        proposal = json.loads(invoke("prism", *self.args, "try", "preview", "1"))
        self.assertTrue(proposal["preview"])
        self.assertEqual(json.loads(self.command("status"))["profiles"]["system"]["epoch"], 0)
        selected = json.loads(invoke("vesh", *self.args, "-c", "astral [@store=astral] switch 1"))
        self.assertEqual(selected["root"], info["root"])
        self.assertTrue(json.loads(self.command("verify"))["content_verified"])
        self.assertEqual(json.loads(self.command("inspect", info["root"]))["generation"], 1)
        self.assertEqual(invoke("vesh", *self.args, "-c", "astral status", status=2), b"")
        self.assertIn(b"Astral (1 installed)", invoke("prism", *self.args, "sysinfo"))
        self.assertIn(b"no store mounted", invoke("vesh", *self.args, "--admin", "-c",
                                               "cap [@admin=wallet] --rights=0; sysinfo"))
        for args in (("switch",), ("list", "0"), ("bogus",), ("rollback",)):
            self.assertEqual(self.command(*args, status=2), b"")

    def test_source(self):
        from castore import encode
        data = encode(source("stream"))
        packet = invoke(*self.sign, data=data)
        self.assertTrue(json.loads(self.command("import", data=packet))["added"])
        sealed = tree("stream")
        self.assertEqual(json.loads(self.command("inspect", "1"))["root"], sealed.index.root.hex())
        bad = self.work/"bad"
        bad.mkdir()
        (bad/"link").symlink_to(self.public)
        self.assertEqual(invoke(*self.sign, "--source", bad, status=2), b"")
        self.assertEqual(invoke(*self.sign, data=data[:-1], status=2), b"")

    def test_layers(self):
        disk = self.work/"fs"
        format_volume(disk, blocks=64)
        with Volume(disk) as fs:
            fs.mkdir("home")
            fs.write("home/a", b"test")
        grant = ("--image", disk, "--cwd", "home", "--write")
        script = ("try --preview tmp { cp-ref [@cwd=cwd] a b }; "
                  "prism try [@store=astral] diff tmp; prism try [@store=astral] commit tmp")
        data = invoke("vesh", *self.args, *grant, "-c", script)
        self.assertIn(b'"changes"', data)
        with Volume(disk) as fs:
            self.assertEqual(fs.read("home/b"), b"test")


if __name__ == "__main__":
    unittest.main(verbosity=2)

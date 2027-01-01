"""Exercise directory confinement on disposable Oxbow volumes."""
import errno
from pathlib import Path
import tempfile
import unittest

from oxbow import Volume, format_volume
from wallet import ALL, DIRECTORY, RO, RW, Right, Wallet, core


class WalletTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name)/"volume"
        format_volume(path, blocks=50)
        self.fs = Volume(path)
        self.addCleanup(self.fs.close)
        self.fs.mkdir("docs")
        self.fs.mkdir("outside")
        self.fs.write("outside/data", b"private")
        self.wallet = Wallet.attach(self.fs, "docs", DIRECTORY)

    def test_rights(self):
        for parent in range(64):
            for ask in range(64):
                valid = all(n & 1 or not n & 31 for n in (parent, ask))
                expected = valid and (ask & parent) == ask
                self.assertEqual(core().call("project", 1, 1, parent, ask, ALL, 0), int(expected))
        self.assertEqual(self.wallet.project(RW, RW).badge(), "[cwd:rw | net:none]")
        self.assertEqual(self.wallet.project(0, 0).badge(), "[cwd:none | net:none]")
        for args in ((RW, RO), (RO, RW, RW), (ALL, ALL), (Right.UNLINK, ALL)):
            with self.assertRaises(PermissionError):
                self.wallet.project(*args)
        create = self.wallet.project(Right.LOOKUP | Right.CREATE, DIRECTORY)
        create.write("x", b"one")
        with self.assertRaises(PermissionError):
            create.write("x", b"two")
        self.assertEqual(self.wallet.read("x"), b"one")
        with self.assertRaises(PermissionError):
            create.read("x")
        with self.assertRaises(PermissionError):
            create.remove("x")

    def test_path_and_typed_glob(self):
        files = [b"-rf", b"--delete", b"a b", b"*", b"$var"]
        for name in files:
            self.wallet.write(name, name)
        grants = list(self.wallet.glob())
        self.assertEqual([g.name for g in grants], sorted(files))
        self.assertEqual([g.read() for g in grants], sorted(files))
        self.assertEqual([g.name for g in self.wallet.glob("-*")], sorted(files[:2]))
        for path in (".", "./", "/", "", "../outside/data", "./../outside", "x//y",
                     "a/", "a\x00b", "x"*41, "a/"*31+"b"):
            with self.assertRaises(ValueError):
                self.wallet.remove(path)
        with self.assertRaises(PermissionError):
            self.wallet.remove(None)
        self.assertEqual(self.fs.read("outside/data"), b"private")

    def test_identity(self):
        self.wallet.write("a", b"first")
        grant, = self.wallet.glob()
        self.wallet.move("a", self.wallet, "b")
        self.wallet.write("a", b"second")
        with self.assertRaises(OSError) as ctx:
            grant.read()
        self.assertEqual(ctx.exception.errno, errno.ESTALE)
        self.fs.rename("docs", "moved")
        self.fs.mkdir("docs")
        with self.assertRaises(OSError) as ctx:
            self.wallet.write("a", b"replacement")
        self.assertEqual(ctx.exception.errno, errno.ESTALE)
        self.assertEqual(self.fs.list("docs"), [])

    def test_explicit_delegation(self):
        for name in ("/", ".", "", "../docs"):
            with self.assertRaises(ValueError):
                Wallet.attach(self.fs, name, DIRECTORY)
        with self.assertRaises(PermissionError):
            Wallet().stat()
        self.wallet.mkdir("child")
        self.wallet.mkdir("other")
        writer = self.wallet.subdir("child", RW)
        reader = writer.project(RO, RO, RO)
        writer.write("note", b"text")
        self.assertEqual(reader.read("./note"), b"text")
        other = self.wallet.subdir("other", RW)
        with self.assertRaises(PermissionError):
            writer.move("note", other, "renamed")
        self.wallet.move("child/note", other, "renamed")
        self.assertEqual(other.read("renamed"), b"text")
        with self.assertRaises(PermissionError):
            reader.subdir("child", RW)


if __name__ == "__main__":
    unittest.main(verbosity=2)

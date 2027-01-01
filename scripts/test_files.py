import tempfile
from pathlib import Path
import unittest

from oxbow import BLOCK, EXEC, READ, Volume, format_volume
from prism_files import clear, copy_file, eraser, listing, remove, undo
from prism_schema import Value
from semisolate import Layer
from wallet import DIRECTORY, RO, Right, Wallet


class Files(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        image = Path(temp.name)/"disk"
        format_volume(image, blocks=80)
        self.image = image
        fs = self.fs = Volume(image)
        self.addCleanup(fs.close)
        fs.mkdir("work")
        fs.write("outside", b"private")
        self.wallet = Wallet.attach(fs, "work", DIRECTORY)

    def test_walk(self):
        w = self.wallet
        w.write("b", b"b")
        w.mkdir("a")
        w.write("a/z", b"xx")
        w.write("a/a", b"x")
        w.write("a/aa", b"")
        w.write("a/A", b"")
        w.write("--delete", b"")
        self.fs.mkdir("work/private", mode=EXEC)
        self.fs.mkdir("work/visible", mode=READ)
        names = [r["path"] for r in listing(w)]
        self.assertEqual(names, ["--delete", "a", "a/A", "a/a", "a/aa", "a/z", "b", "private", "visible"])
        self.assertEqual([r["path"] for r in listing(w, depth=1)], names[:2]+names[6:])
        self.assertEqual([r["path"] for r in listing(w, "a")], names[2:6])
        self.assertEqual(listing(w, "a/a")[0]["size"], 1)
        self.assertEqual(listing(w, "a/a")[0]["depth"], 0)
        for path in ("private", "visible"):
            with self.assertRaises(PermissionError):
                listing(w, path)
        with self.assertRaises(PermissionError):
            listing(w.project(Right.LOOKUP, RO))

    def test_full_chain(self):
        w = self.wallet
        for depth in range(1, 30):
            w.mkdir("/".join("x"*depth))
        self.assertEqual([r["depth"] for r in listing(w)], list(range(1, 30)))
        self.assertEqual(len(listing(w, depth=12)), 12)

    def test_two_grants(self):
        w = self.wallet
        w.mkdir("target")
        w.write("source", b"data")
        dst = w.subdir("target", Right.LOOKUP | Right.CREATE)
        args = dict(arg_source="source", arg_target="copy")
        self.assertEqual(copy_file(w.project(RO, RO), dst, args)[0]["shared"], 1)
        self.assertEqual(w.read("target/copy"), b"data")
        with self.assertRaises(PermissionError):
            copy_file(w, dst, dict(args, replace=True))
        moved = copy_file(w, dst, dict(args, arg_target="new"), move=True)[0]
        self.assertEqual(moved["source"], moved["target"])
        self.assertEqual(w.read("target/new"), b"data")
        with self.assertRaises(FileNotFoundError):
            w.read("source")

    def test_scrub_and_unlink(self):
        w = self.wallet
        self.assertEqual(clear(b"abc"*(BLOCK+3)), bytes(3*(BLOCK+3)))
        small = bytearray(b"x")
        self.assertEqual(eraser().call("wipe", small), 0)
        self.assertEqual(small, b"x")
        for file in ("-rf", "--delete", "safe"):
            w.write(file, b"*")
        with self.assertRaises(PermissionError):
            remove(w, "safe")
        with Layer(self.fs) as draft:
            child = draft.delegate(w)
            removed = remove(child, Value("-*", glob=True), scrub=True)
            self.assertEqual([r["path"] for r in removed], ["--delete", "-rf"])
            self.assertEqual(len(listing(child)), 1)
        self.assertEqual(len(listing(w)), 3)
        with Layer(self.fs) as draft:
            remove(draft.delegate(w), "-rf")
            draft.commit()
        self.assertEqual([r["path"] for r in listing(w)], ["--delete", "safe"])


    def test_undo_after_remount(self):
        w = self.wallet
        w.mkdir("keep")
        w.write("-a", b"a"*(BLOCK+51))
        w.write("-b", b"b")
        old = w.stat("-a").inode
        with Layer(self.fs) as draft:
            remove(draft.delegate(w), Value("-*", glob=True), scrub=True)
            epoch = draft.commit()
        self.fs.close()
        with Volume(self.image) as fs:
            w = Wallet.attach(fs, "work", DIRECTORY)
            for wrong in (w.subdir("keep", DIRECTORY), w.project(RO, RO)):
                with self.assertRaises(PermissionError):
                    undo(wrong, epoch)
            self.assertEqual(undo(w, epoch), epoch+1)
            self.assertNotEqual(w.stat("-a").inode, old)
            self.assertEqual(w.read("-a"), b"a"*(BLOCK+51))
            self.assertEqual(w.read("-b"), b"b")
            with self.assertRaises(ValueError):
                undo(w, epoch)
            self.assertEqual(fs.read("outside"), b"private")

    def test_undo_requires_an_unmixed_removal(self):
        w = self.wallet
        w.write("victim", b"v")
        with Layer(self.fs) as draft:
            child = draft.delegate(w)
            remove(child, "victim")
            child.write("file", b"new")
            epoch = draft.commit()
        with self.assertRaises(ValueError):
            undo(w, epoch)
        self.assertEqual(w.read("file"), b"new")
        self.fs.remove("outside")
        with self.assertRaises(PermissionError):
            undo(w, self.fs.generation)


if __name__ == "__main__":
    unittest.main(verbosity=2)

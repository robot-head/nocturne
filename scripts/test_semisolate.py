"""Isolated Oxbow edits, selective commits and real foreground crash points."""
import errno
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from oxbow import Volume, engine, format_volume
from semisolate import Layer
from wallet import DIRECTORY, RO, Wallet


class LayerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core = engine()

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.image = Path(scratch.name) / "main"
        format_volume(self.image, core=self.core, blocks=96)
        with self.mount() as fs:
            fs.mkdir("work")
            fs.write("work/x", b"x")
            fs.checkpoint()

    def mount(self, path=None, **kwargs):
        return Volume(path or self.image, core=self.core, background=False, **kwargs)

    def test_stack_and_rollback(self):
        original = self.image.read_bytes()
        with self.mount() as fs:
            directory = Wallet.attach(fs, "work", DIRECTORY)
            with Layer(fs) as outer:
                edit = outer.delegate(directory)
                edit.write("x", b"outer")
                with Layer(outer) as inner:
                    child = inner.delegate(edit)
                    with self.assertRaises(PermissionError):
                        inner.delegate(directory)
                    child.write("y", b"new")
                    child.write("x", b"inner")
                    self.assertEqual(edit.read("x"), b"outer")
                    self.assertEqual(directory.read("x"), b"x")
                    for wrong in (outer.close, outer.commit, fs.close):
                        with self.assertRaises(BlockingIOError):
                            wrong()
                    inner.commit()
                self.assertEqual(edit.read("x"), b"inner")
                self.assertEqual(edit.read("y"), b"new")
                self.assertEqual([x.action for x in outer.diff()], ["update", "create"])
                with self.assertRaises(ValueError):
                    child.read("x")
            with self.assertRaises(ValueError):
                edit.read("x")
            self.assertEqual(directory.read("x"), b"x")
            self.assertEqual(self.image.read_bytes(), original)

    def test_assemble_read_only_tree(self):
        with self.mount() as fs, Layer(fs) as layer:
            root = Wallet.attach(fs, "work", DIRECTORY)
            dst = layer.delegate(root)
            dst.mkdir("new")
            dst.write("new/item", b"file", mode=1)
            with self.assertRaises(PermissionError):
                layer.finish_directory("work", 5)
            with self.assertRaises(PermissionError):
                dst.finish_directory("new/item", 1)
            with self.assertRaises(PermissionError):
                root.finish_directory("x", 1)
            with Layer(layer) as nested:
                with self.assertRaises(PermissionError):
                    nested.delegate(dst).finish_directory("new", 5)
            dst.finish_directory("new", 5)
            with self.assertRaises(PermissionError):
                dst.finish_directory("new", 7)
            with self.assertRaises(PermissionError):
                dst.write("new/later", b"no")
            layer.commit()
        with self.mount() as fs:
            self.assertEqual(fs.read("work/new/item"), b"file")
            self.assertEqual(fs.stat("work/new").mode, 13)
            self.assertEqual(fs.stat("work/new/item").mode, 1)

    def test_consistent_commit(self):
        with self.mount() as fs, Layer(fs) as layer:
            start = fs.generation
            layer.write("work/x", b"first")
            with Layer(layer) as child:
                child.write("work/x", b"second")
                child.mkdir("work/d")
                child.write("work/d/note", b"test")
                child.commit()
            layer.rename("work/x", "work/d/x")
            self.assertEqual(fs.generation, start)
            self.assertEqual(layer.commit(), start+1)
        with self.mount() as fs:
            self.assertEqual(fs.read("work/d/x"), b"second")
            self.assertEqual(fs.read("work/d/note"), b"test")
            self.assertEqual(fs.generation, start+1)

    def test_selective(self):
        with self.mount() as fs, Layer(fs) as layer:
            layer.mkdir("work/keep")
            layer.write("work/keep/new", b"included")
            layer.write("work/x", b"not included")
            chosen = {op.new: op.slot for op in layer.diff()}
            gen = fs.generation
            with self.assertRaises(ValueError):
                layer.commit([chosen[b"work/keep/new"]])
            with self.assertRaises(ValueError):
                layer.commit([30])
            self.assertEqual(fs.generation, gen)
            self.assertEqual(layer.commit([chosen[b"work/keep"], chosen[b"work/keep/new"]]), gen+1)
            self.assertEqual(fs.read("work/x"), b"x")
            self.assertEqual(fs.read("work/keep/new"), b"included")

    def test_donation_and_rollback_on_failure(self):
        with self.mount() as fs:
            with self.assertRaises(PermissionError):
                with Layer(fs) as layer:
                    reader = layer.delegate(Wallet.attach(fs, "work", RO))
                    layer.write("work/x", b"temp")
                    reader.remove("x")
            self.assertEqual(fs.read("work/x"), b"x")
            with Layer(fs) as layer:
                layer.remove("work/x")
                layer.write("work/new", b"new")
                change, = layer.diff()
                self.assertEqual((change.action, change.old, change.new),
                                 ("replace", b"work/x", b"work/new"))
                layer.commit()
            self.assertEqual(fs.read("work/new"), b"new")

    def test_selective_reflink(self):
        with self.mount() as fs:
            wallet = Wallet.attach(fs, "work", DIRECTORY)
            with Layer(fs) as layer:
                child = layer.delegate(wallet)
                readonly = child.project(RO, RO)
                with self.assertRaises(PermissionError):
                    child.reflink("x", readonly, "clone")
                readonly.reflink("x", child, "clone")
                child.write("x", b"new data")
                self.assertEqual(child.read("clone"), b"x")
                self.assertEqual(wallet.read("x"), b"x")
                slot = next(c.slot for c in layer.diff() if c.new == b"work/clone")
                layer.commit([slot])
            self.assertEqual(wallet.stat("x").pages, wallet.stat("clone").pages)
            wallet.write("clone", b"different")
            self.assertEqual(wallet.read("x"), b"x")

    def test_stale_snapshot_stays_readable(self):
        with self.mount() as fs, Layer(fs) as waiting:
            waiting.write("work/candidate", b"later")
            for i in range(25):
                fs.write("work/x", bytes([i]))
                if i % 3 == 0:
                    fs.checkpoint()
            self.assertEqual(waiting.read("work/x"), b"x")
            with self.assertRaises(OSError) as failure:
                waiting.commit()
            self.assertEqual(failure.exception.errno, errno.EAGAIN)
            with self.assertRaises(FileNotFoundError):
                fs.read("work/candidate")
            self.assertEqual(fs.read("work/x"), bytes([24]))

    def test_crash_atomic_multi_edit(self):
        for phase in ("data", "data-sync", "commit", "commit-sync"):
            path = self.image.with_suffix("."+phase)
            shutil.copyfile(self.image, path)
            pid = os.fork()
            if pid == 0:
                def interrupt(point, address, data):
                    if point == phase:
                        os._exit(65)
                try:
                    with self.mount(path, observe=interrupt) as fs, Layer(fs) as layer:
                        layer.write("work/x", b"changed")
                        layer.write("work/y", b"second")
                        layer.rename("work/x", "work/moved")
                        layer.commit()
                finally:
                    os._exit(99)
            _, status = os.waitpid(pid, 0)
            self.assertEqual(os.waitstatus_to_exitcode(status), 65)
            with self.mount(path) as fs:
                files = {e.name: fs.read(b"work/"+e.name) for e in fs.list("work")}
                after = {b"moved": b"changed", b"y": b"second"}
                self.assertEqual(files, after if phase == "commit-sync" else {b"x": b"x"})


if __name__ == "__main__":
    unittest.main(verbosity=2)

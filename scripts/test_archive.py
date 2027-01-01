import json
from pathlib import Path
import tempfile
import unittest

from castore import Archive, encode
from oxbow import Volume, format_volume
from test_identity import invoke


class ArchiveCLI(unittest.TestCase):
    def test_raw(self):
        for raw in (b"", bytes(4096), b"compress me"*8000):
            data = invoke("prism", "archive", "--name=src/log", data=raw)
            self.assertEqual(Archive(data).read("src/log"), raw)
            self.assertEqual(invoke("prism", "archive", "--unpack", data=data), raw)
        self.assertEqual(invoke("vesh", "-c", "archive |> archive --unpack", data=b"hey"), b"hey")
        for args in [("--name=../a",), ("--name=a", "--unpack"), ("--tree=missing",)]:
            self.assertEqual(invoke("prism", "archive", *args, status=2), b"")

    def test_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            disk = Path(tmp)/"fs"
            format_volume(disk, blocks=64)
            grant = ("--image", disk, "--cwd", "project")
            with Volume(disk) as fs:
                fs.mkdir("project")
                fs.mkdir("project/input")
                fs.mkdir("project/input/empty")
                fs.write("project/input/first", b"first", mode=5)
                fs.write("project/input/second", b"second")
                epoch = fs.generation
            data = invoke("prism", *grant, "archive", "--tree=input")
            tree = Archive(data)
            self.assertEqual(tree.read("first"), b"first")
            self.assertEqual(tree.index.entries[b"empty"].mode, 15)
            shell = "archive [@cwd=cwd] --tree=input |> archive [@cwd=cwd] --unpack --tree=output"
            self.assertEqual(invoke("vesh", *grant, "-c", shell, status=2), b"")
            receipt = json.loads(invoke("vesh", *grant, "--write", "-c", shell))
            self.assertEqual(receipt["root"], tree.index.root.hex())
            self.assertEqual(receipt["entries"], 3)
            self.assertEqual(invoke("prism", *grant, "archive", "--tree=output"), data)
            with Volume(disk) as fs:
                self.assertEqual(fs.generation, epoch+1)
                self.assertEqual(fs.stat("project/output/first").mode, 5)
                self.assertEqual(fs.read("project/output/second"), b"second")
            self.assertEqual(invoke("vesh", *grant, "--write", "-c", shell, status=2), b"")

    def test_atomic(self):
        with tempfile.TemporaryDirectory() as tmp:
            disk = Path(tmp)/"fs"
            format_volume(disk, blocks=64)
            with Volume(disk) as fs:
                epoch = fs.mkdir("home")
            args = ("prism", "--image", disk, "--cwd", "home", "--write",
                    "archive", "--tree=new", "--unpack")
            data = encode([("ro", 13, b""), ("ro/x", 1, b"original"), ("second", 3, bytes(4096))])
            damaged = bytearray(data)
            tree = Archive(data)
            key = tree.index.entries[b"second"].leaves[0]
            start, length = tree.offsets[key]
            damaged[start+length-1] ^= 1
            for bad in (bytes(damaged), data[:-1], encode([("a", 3, bytes(32769))]),
                        encode([("ok", 3, b"ok"), ("x"*41, 1, b"x")])):
                self.assertEqual(invoke(*args, data=bad, status=2), b"")
                with Volume(disk) as fs:
                    self.assertEqual(fs.generation, epoch)
                    self.assertFalse(fs.list("home"))
            invoke(*args, data=data)
            with Volume(disk) as fs:
                self.assertEqual(fs.stat("home/new/ro").mode, 13)
                self.assertEqual(fs.read("home/new/ro/x"), b"original")
                self.assertEqual(fs.generation, epoch+1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

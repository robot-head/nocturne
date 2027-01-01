import mmap
import random
import struct
from tempfile import TemporaryFile
import unittest

from castore import Archive, Index, Tree, canonical, encode

A = b"a"*4096
B = random.Random(15).randbytes(4096)
ITEMS = [(b"etc", 15, b""), ("etc/conf", 3, B), ("usr", 15, b""),
         ("usr/naïve", 5, A+A+B), ("x", 1, b""), ("x2", 3, A+b"!")]


class Castore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = encode(ITEMS)
        cls.valid = Archive(cls.archive)

    def test_index(self):
        self.assertEqual(self.archive, encode(reversed(ITEMS)))
        self.assertLess(len(self.archive), 5200)
        index = self.valid.index
        self.assertEqual(index.expanded, 20481)
        self.assertEqual(len(index.sizes), 3)
        self.assertEqual(len(index.entries), 6)
        self.assertEqual(self.valid.read("usr/naïve"), A+A+B)
        with self.assertRaises(IsADirectoryError):
            self.valid.read("etc")
        with self.assertRaises(FileNotFoundError):
            self.valid.read("missing")
        with self.assertRaises(ValueError):
            self.valid.read("x2", limit=4096)
        with self.assertRaises(ValueError):
            encode(ITEMS, limit=819)
        with self.assertRaises(ValueError):
            Archive(self.archive, bytes(32))
        with TemporaryFile() as stream:
            stream.write(self.archive)
            stream.flush()
            with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as src:
                self.assertEqual(Archive(src, index.root).verify(), index.root)
        self.assertEqual(Archive(encode([])).index.expanded, 0)
        self.assertEqual(len(Archive(encode([])).index.sizes), 0)

    def test_propagation(self):
        base = self.valid.index
        changed = Archive(encode([*ITEMS[:1], ("etc/conf", 3, A), *ITEMS[2:]])).index
        for path in [b"", b"etc", b"etc/conf"]:
            self.assertNotEqual(base.nodes[path], changed.nodes[path])
        self.assertEqual(base.nodes[b"usr"], changed.nodes[b"usr"])
        mode = Archive(encode([*ITEMS[:1], ("etc/conf", 1, B), *ITEMS[2:]])).index
        self.assertNotEqual(base.root, mode.root)
        self.assertEqual(base.nodes[b"etc/conf"], mode.nodes[b"etc/conf"])

    def test_lazy(self):
        index = Index(self.valid.index.raw, self.valid.index.root)
        hits = []

        def load(key):
            hits.append(key)
            return self.valid.record(key)

        tree = Tree(index, load)
        self.assertEqual(tree.read("x"), b"")
        self.assertEqual(hits, [])
        self.assertEqual(tree.read("etc/conf"), B)
        self.assertEqual(len(hits), 1)
        start, length = self.valid.offsets[hits[0]]
        damaged = bytearray(self.archive)
        damaged[start+length-1] ^= 1
        broken = Archive(bytes(damaged), index.root)
        self.assertEqual(broken.read("x2"), A+b"!")
        with self.assertRaises(ValueError):
            broken.read("etc/conf")
        with self.assertRaises(ValueError):
            broken.verify()

    def test_reject(self):
        for p in (b"", b".", b"./a", b"..", b"a/..", b"../x", b"abc//def", b"/x", b"x/",
                  b"\\share", b"C:drive", b"a\n", b"\xff", b"x\0y", b"x"*256, b"p/"*64+b"x",
                  "i\u0308"):
            with self.subTest(path=p), self.assertRaises(ValueError):
                canonical(p)
        for bad in [[("item", 0, b"")], [("bad", 15, b"dir")], [("a/b", 1, A)],
                    [("a", 1, A), ("a/b", 1, B)], [("a", 1, A), ("a", 1, B)]]:
            with self.assertRaises(ValueError):
                encode(bad)
        for i in (*range(len(self.valid.index.raw)), len(self.archive)-1):
            with self.assertRaises(ValueError):
                Archive(self.archive[:i])
        with self.assertRaises(ValueError):
            Archive(self.archive+b"x")
        for i in range(len(self.valid.index.raw)):
            bad = bytearray(self.archive)
            bad[i] ^= 0x80
            with self.subTest(at=i), self.assertRaises(ValueError):
                Archive(bytes(bad), self.valid.index.root)
        for pos, _ in self.valid.offsets.values():
            bad = bytearray(self.archive)
            struct.pack_into("<H", bad, pos+2, 65535)
            with self.assertRaises(ValueError):
                Archive(bytes(bad))


if __name__ == "__main__":
    unittest.main(verbosity=2)

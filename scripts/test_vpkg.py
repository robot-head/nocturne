from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from castore import Archive, encode
from prism_vault import Vault
from vpkg import Envelope, Publisher, Trust, Vpkg, sign, write


class Packages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        keys = cls.enterClassContext(TemporaryDirectory())
        cls.vault = cls.enterClassContext(Vault(Path(keys)))
        cls.vault.run("create", "builder")
        cls.public = cls.vault.run("public", "builder")
        cls.trust = Trust([Publisher(cls.public, 3)])
        cls.archive = Archive(encode([("alpha", 1, b"alpha"), ("beta", 3, b"x"*8193)]))
        stream = BytesIO()
        write(stream, cls.archive, cls.vault, "builder", 123)
        cls.blob = stream.getvalue()
        cls.header = Envelope(cls.blob, cls.trust)

    def test_signed_tree(self):
        header = Envelope(self.header.raw, self.trust)
        package = Vpkg(self.blob, self.trust)
        self.assertEqual(package.tree.read("beta"), b"x"*8193)
        self.assertEqual(package.tree.verify(), header.root)
        self.assertEqual(len(header.records), 3)
        self.assertEqual(header.root, self.archive.index.root)
        self.assertEqual(header.stamp, 123)
        fresh = Envelope(sign(self.archive, self.vault, "builder", 321), self.trust)
        self.assertEqual(fresh.root, header.root)
        self.assertNotEqual(fresh.raw, header.raw)
        self.assertEqual(fresh.publisher.ceiling, 3)
        with self.assertRaises(ValueError):
            Envelope(self.header.raw, self.trust, bytes(32))

    def test_metadata(self):
        with self.assertRaises(PermissionError):
            Vpkg(self.blob, Trust([]))
        with self.assertRaises(ValueError):
            Trust([Publisher(self.public, 1), Publisher(self.public, 2)])
        for pos in (0, 4, 7, 8, 14, 16, 20, 21, 22, 23, 24, 32, 63, 64, 100,
                    3373, 3381, 3390, 3405, 3421, len(self.header.raw)-1):
            data = bytearray(self.blob)
            data[pos] ^= 1
            with self.subTest(at=pos), self.assertRaises((ValueError, PermissionError)):
                Vpkg(bytes(data), self.trust)
        for data in (self.blob[:3], self.header.raw, self.blob[:-1], self.blob+b"."):
            with self.assertRaises(ValueError):
                Vpkg(data, self.trust)

    def test_fault_checks(self):
        key = self.archive.index.entries[b"beta"].leaves[0]
        off, size = self.archive.offsets[key]
        pos = len(self.header.raw)+off-len(self.archive.index.raw)+size-1
        data = bytearray(self.blob)
        data[pos] ^= 1
        package = Vpkg(bytes(data), self.trust)
        self.assertEqual(package.tree.read("alpha"), b"alpha")
        with self.assertRaises(ValueError):
            package.tree.read("beta")
        # An external page reader can only return records from this signed table.
        empty = self.header.bind(lambda _: b"")
        with self.assertRaises(ValueError):
            empty.page(key)


if __name__ == "__main__":
    unittest.main(verbosity=2)

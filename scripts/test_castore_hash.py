from blake3 import blake3
import unittest

from castore_hash import digest, node


class Hash(unittest.TestCase):
    def test_blake3(self):
        for n in [0, 1, 31, 63, 64, 65, 128, 1023, 1024, 1025, 2048,
                  3072, 4095, 4096, 4097, 8192, 16378, 32768, 131072]:
            data = (bytes(range(251))*(1+n//251))[:n]
            self.assertEqual(digest(data), blake3(data).digest(), n)

    def test_domain(self):
        leaf = node(b"B", b"abc")
        self.assertNotEqual(leaf, digest(b"abc"))
        self.assertNotEqual(leaf, node(b"D", b"abc"))
        self.assertNotEqual(leaf, node(b"B", b"abc\0"))
        with self.assertRaises(ValueError):
            node(b"", b"abc")


if __name__ == "__main__":
    unittest.main(verbosity=2)

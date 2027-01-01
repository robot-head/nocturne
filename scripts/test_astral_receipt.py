import random
import unittest

from astral_receipt import issue, replay


class Receipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proof = issue()

    def test_rewrites(self):
        self.assertEqual(self.proof[:5], b"VRWC\2")
        self.assertEqual(self.proof, issue())
        replay(self.proof, 0, 0)
        for bad in (b"", self.proof[:-1], self.proof+b"\0", bytes(129)):
            with self.assertRaises(PermissionError):
                replay(bad, 0, 0)
        for i in range(len(self.proof)):
            modified = bytearray(self.proof)
            modified[i] ^= 1
            with self.assertRaises(PermissionError, msg=f"offset {i}"):
                replay(bytes(modified), 0, 0)

    def test_authority(self):
        full = (1 << 64)-1
        rng = random.Random(11)
        for index in range(64):
            perm = 1 << index
            mask = rng.getrandbits(64) | perm
            replay(self.proof, mask, mask)
            replay(self.proof, mask, full)
            with self.assertRaises(PermissionError):
                replay(self.proof, mask, full ^ perm)


if __name__ == "__main__":
    unittest.main(verbosity=2)

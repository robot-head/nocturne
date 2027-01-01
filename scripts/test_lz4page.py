import random
import unittest

import lz4.block
from lz4page import compress, inflate


class Pages(unittest.TestCase):
    def test_interop(self):
        rng = random.Random(2026)
        for n in [*range(33), 254, 255, 269, 270, 271, 511, 4095, 4096, *rng.choices(range(4097), k=160)]:
            for raw in (bytes(n), rng.randbytes(n), rng.randbytes(16)*(n//16)+bytes(n%16),
                        bytes(rng.choices(range(5), k=n))):
                block = compress(raw)
                self.assertEqual(inflate(block, n), raw)
                self.assertEqual(lz4.block.decompress(block, uncompressed_size=n), raw)
                for mode in ("default", "high_compression"):
                    ref = lz4.block.compress(raw, mode=mode, store_size=False)
                    self.assertEqual(inflate(ref, n), raw)

    def test_bad(self):
        for block, size in [(b"", 0), (b"\xf0", 0), (b"\xf0\xff", 270), (b"\x10", 1),
                            (b"\x1fa\0\0\x50abcde", 25), (b"\x1fa\2\0\x50abcde", 25),
                            (b"\x1fa\1\0\xff", 275), (b"\0", -1), (b"\0", 4097)]:
            with self.assertRaises(ValueError):
                inflate(block, size)
        with self.assertRaises(ValueError):
            compress(bytes(4097))
        encoded = compress(b"ab"*2048)
        for i in range(len(encoded)):
            with self.assertRaises(ValueError):
                inflate(encoded[:i], 4096)
        with self.assertRaises(ValueError):
            inflate(encoded, 4095)


if __name__ == "__main__":
    unittest.main(verbosity=2)

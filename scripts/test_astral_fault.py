"""Check independent LZ4 and Castore BLAKE3 leaves against Vesper materialization."""
import random
import struct
import unittest

from blake3 import blake3
from lz4.block import compress

from astral_fault import LAYOUT, RELA, frame, handler
from castore import PAGE, RECORD


def leaf(data):
    return blake3(b"Nocturne/Castore/v1\0B"+struct.pack("<Q", len(data))+data).digest()


def encode(data):
    raw = compress(data, store_size=False)
    if len(raw) < len(data):
        return RECORD.pack(len(data), len(raw))+raw
    return RECORD.pack(len(data), 0)+data


class Faults(unittest.TestCase):
    def test_blocks(self):
        rng = random.Random(417)
        for n in (1, 4, 7, 8, 25, 65, 1024, 2048, 4067, 4095, PAGE):
            for data in (rng.randbytes(n), bytes(n), (b"abcdef"*PAGE)[:n]):
                record = encode(data)
                expected = data.ljust(PAGE, b"\0")
                self.assertEqual(frame(record, leaf(data), "rv64", 0x400000, n, 0), expected)
                with self.assertRaises(ValueError):
                    frame(record, bytes(32), "rv64", 0x400000, n, 0)
                with self.assertRaises(ValueError):
                    frame(record+b"\0", leaf(data), "rv64", 0x400000, n, 0)

    def test_relative(self):
        for arch, code in (("rv64", 3), ("aarch64", 1027), ("x86_64", 8)):
            data = bytes(PAGE)
            offsets = tuple(range(PAGE, 2*PAGE, 8))
            relocations = b"".join(RELA.pack(i, code, i+7) for i in offsets)
            actual = frame(encode(data), leaf(data), arch, 0x4000, 2*PAGE, PAGE, relocations)
            self.assertEqual(actual, b"".join(struct.pack("<Q", i+7+0x4000) for i in offsets))
            for bad in ((PAGE, code, -1), (PAGE, code, 2*PAGE), (PAGE, code | (1 << 32), 0),
                        (0, code, 1), (PAGE+1, code, 1), (2*PAGE, code, 1), (PAGE, 2, 1)):
                with self.assertRaises(ValueError):
                    frame(encode(data), leaf(data), arch, 0x4000, 2*PAGE, PAGE, RELA.pack(*bad))

    def test_atomic(self):
        data = b"fixed-size test"
        code = RELA.pack(0, 3, 1)
        ok = LAYOUT.pack(1, PAGE, len(data), 0)
        for fields in ((1, 0, 15, 0), (0, PAGE, 15, 0), (1, PAGE+1, 15, 0),
                       (1, PAGE, 16, 0), (1, 1 << 38, 15, 0), (2, (1 << 64)-PAGE, 15, 0),
                       (3, PAGE, (1 << 64)-1, 0)):
            self.refusal(data, LAYOUT.pack(*fields), b"")
        for bad in (code*2, code+RELA.pack(8, 3, 7), code[:16]):
            self.refusal(data, ok, bad)
        self.refusal(data, ok, code, payload=b"\x00\x00\x00")

    def refusal(self, data, layout, relocations, payload=None):
        dst = bytearray([13])*PAGE
        self.assertEqual(handler().call("materialize", payload or data, leaf(data), layout,
                                        relocations, len(data), dst), 0)
        self.assertEqual(dst, bytearray([13])*PAGE)


if __name__ == "__main__":
    unittest.main(verbosity=2)

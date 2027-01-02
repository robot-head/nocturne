"""Compare the fixed Vulkan kernels to independent integer references."""
from itertools import accumulate
import os
from pathlib import Path
import struct
import subprocess
import unittest

from rv64 import ROOT

MASK = 0xffffffff


def pack(values):
    return struct.pack(f"<{len(values)}I", *(v & MASK for v in values))


class Compute(unittest.TestCase):
    def invoke(self, payload, ok=True):
        driver = Path(os.environ.get("NOCTURNE_VELLO", ROOT/"build/vello/debug/nocturne-vello"))
        proc = subprocess.run([driver, "--tile"], input=payload, capture_output=True, timeout=60)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return proc.stdout

    def test_scan(self):
        requests = bytearray()
        expected = bytearray()
        for serial, n in enumerate((1, 2, 4, 221, 255, 256, 257, 593, 1024, 4096, 33), 1):
            data = [MASK if i & 2 else 231*i for i in range(n)]
            requests += b"NGP1"+pack([serial, 1, n])+pack(data)
            expected += pack(list(accumulate(data, initial=0))[:-1])
        self.assertEqual(self.invoke(requests), expected)

    def test_product(self):
        requests = bytearray()
        expected = bytearray()
        for serial, n in enumerate((1, 2, 8, 13, 16, 22, 32, 3), 1):
            a = [(i+3)*124731 for i in range(n*n)]
            b = [MASK-i*29 for i in range(n*n)]
            requests += b"NGP1"+pack([serial, 2, n])+pack(a+b)
            out = [sum(a[y*n+k]*b[k*n+x] for k in range(n))
                   for y in range(n) for x in range(n)]
            expected += pack(out)
        self.assertEqual(self.invoke(requests), expected)

    def test_refused(self):
        for payload in (b"NG", b"???1"+pack([1, 1, 4]),
                        *(b"NGP1"+pack(q) for q in ([2, 1, 1], [1, 3, 2], [1, 1, 0],
                                                     [1, 1, 4097], [1, 2, 33], [1, 2, 2, 99]))):
            with self.subTest(payload=payload):
                self.assertEqual(self.invoke(payload, ok=False), b"")


if __name__ == "__main__":
    unittest.main()

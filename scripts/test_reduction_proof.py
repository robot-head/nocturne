"""Specialize only the numeric tail of a checked pipeline, then replay it."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from blake3 import blake3

from prism_schema import CliDiag
from reduction_proof import ROOTS, model, verify
from vesh_build import ROOT, build, plan, predicates

CASE = b'vscan --metrics |>> vrel --field=@latency_us --ge=50 --project="service_id,latency_us" |> vrel --field=@service_id --lt=5 --count --sum=latency_us\n'


class Numeric(unittest.TestCase):
    def test_specialization(self):
        pipe = plan(CASE)
        self.assertEqual(tuple(predicates(pipe)), ((2, "ge", 50), (1, "lt", 5)))
        raw = model(tuple(predicates(pipe)), 2)
        self.assertIn("decide (r 2 ≥ 50)".encode(), raw)
        self.assertIn(b"decide (r 1 < 5)", raw)
        self.assertIn(b"def measure : Measure := fun r => r 2", raw)
        self.assertNotIn(b"latency_us", raw)
        for col, op, value in [(6, "eq", 0), (1, "=", 3), (0, "lt", 1 << 64),
                               ("row", "eq", 1), (2, "eq", -1), (0, "gt", "2")]:
            with self.assertRaises(ValueError):
                model(((col, op, value),), None)
        self.assertRaises(ValueError, model, (), "untrusted")
        self.assertRaises(CliDiag, verify, plan("vscan"))

    def test_rejected(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/"refused"
            with patch("reduction_proof.certify", side_effect=ValueError("declined")) as check, \
                 patch("vesh_build.compile_object", side_effect=AssertionError("unexpected compilation")):
                with self.assertRaises(ValueError):
                    build('vscan "source-is-private" |>> vrel --count', path, "x86_64", verify_reduction=True)
            self.assertFalse(path.exists())
            self.assertNotIn(b"source-is-private", check.call_args.kwargs["source_text"])

    def test_lean_cases(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/"Reduction.lean"
            for tests, total in [((), None), (((1, "gt", 7),), 2),
                                 (((0, "eq", 1), (0, "eq", 1), (1, "ge", 0)), None)]:
                path.write_bytes(model(tests, total))
                subprocess.run([os.environ.get("VESPER_LEAN", "lean"), "-j1",
                                "-DwarningAsError=true", path], check=True, timeout=300)

    def test_replay(self):
        with TemporaryDirectory() as temp:
            src, dst = Path(temp)/"slow.vesh", Path(temp)/"slow"
            src.write_bytes(CASE)
            raw = subprocess.check_output([ROOT/"bin/vesh", "--build", src, "--verify-reduction",
                                           "-o", dst], timeout=5400)
            record = json.loads(raw)
            self.assertEqual(record["source"], blake3(CASE).hexdigest())
            self.assertEqual(record["artifact"], blake3(dst.read_bytes()).hexdigest())
            self.assertEqual(record["filters"], 2)
            self.assertEqual(record["outputs"], ["count", "sum"])
            cert = record["certificate"]
            self.assertEqual(cert["audit"]["theorems"], sorted(ROOTS))
            self.assertEqual(cert["closure"]["roots"], list(ROOTS))
            self.assertEqual(cert["closure"]["controls"], 42)
            self.assertGreater(cert["closure"]["checked"], len(ROOTS))
            rows = b"1,3,75,200,9,0\n2,4,42,200,8,0\n3,99,91,100,1,0\n"
            self.assertEqual(subprocess.check_output([dst], input=rows), b'{"count":1,"sum":75}\n')


if __name__ == "__main__":
    unittest.main(verbosity=2)

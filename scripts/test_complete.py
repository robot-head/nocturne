import json
import os
import select
import subprocess
import random
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from oxbow import Volume, format_volume
from prism_columns import Batch, Layout, MAX
from prism_scan import METRICS
from test_identity import invoke
from rv64 import ROOT
from vesh_complete import Sample, candidates, evaluator, page
from wallet import RO, Right, Wallet


class Predict(unittest.TestCase):
    def test_pipe(self):
        w = Wallet()
        schema = 'vscan --metrics |>> '
        self.assertEqual(candidates(schema, w), ["vrel", "vsort", "vtop", "vwire"])
        self.assertEqual(candidates("sysinfo |>> ", w), [])
        self.assertIn("vscan", candidates("vscan |~> ", w))
        self.assertNotIn("vsort", candidates("vscan |~> ", w))
        self.assertEqual(candidates(schema+"vrel --field=@la", w), ["--field=@latency_us"])
        self.assertEqual(candidates("vscan !> vrel --group=@c", w), ["--group=@code", "--group=@capability"])
        self.assertEqual(candidates("vscan !> vsort --by=", w), ["--by=@offset"])
        self.assertEqual(candidates("vscan --metrics |>> vrel --project=service_id |> vsort --by=@", w),
                         ["--by=@service_id"])
        self.assertEqual(candidates('vscan --metrics --', w), ["--threads="])
        self.assertEqual(candidates('vscan "unterminated', w), [])
        self.assertEqual(candidates("vscan --metrics |>> vtop --by=@path", w), [])
        self.assertEqual(candidates("x"*2049, w), [])
        self.assertNotIn("walk", candidates("", w))
        self.assertEqual(candidates("f", Wallet(Right.NETWORK)), ["fetch"])
        self.assertEqual(candidates("fetch [@net=api_grant] --token=secret\"foo\"",
                                    Wallet(Right.NETWORK)), [])
        self.assertEqual(json.loads(invoke("vesh", "--complete", schema+"vsort --by=@t")),
                         ["--by=@timestamp_us", "--by=@trace_span_id"])

    def test_ambient_free(self):
        with tempfile.TemporaryDirectory() as d:
            image = Path(d)/"disk"
            format_volume(image, blocks=48)
            with Volume(image) as fs:
                fs.mkdir("data")
                wallet = Wallet.attach(fs, "data", RO)
                with patch.object(fs, "stat", side_effect=AssertionError), \
                     patch.object(fs, "read", side_effect=AssertionError), \
                     patch.object(fs, "_read", side_effect=AssertionError):
                    self.assertEqual(candidates("let cap k = path\"logs\"; walk [@cwd=k] |> ", wallet), [])
                    self.assertEqual(candidates("walk [@cwd=cwd] |> vsort --by=@d", wallet), ["--by=@depth"])
                    self.assertEqual(candidates("u", wallet), [])
                    self.assertEqual(candidates("w", wallet), ["walk"])

    def test_interactive_tab(self):
        master, replica = os.openpty()
        self.addCleanup(os.close, master)
        child = subprocess.Popen([ROOT/"bin/vesh"], stdin=replica, stdout=replica, stderr=replica,
                                 env=os.environ | {"TERM": "xterm-256color"})
        os.close(replica)

        def prompt():
            out = b""
            while b" > " not in out and len(out) < 65536:
                if not select.select([master], [], [], 180)[0]:
                    self.fail("missing prompt")
                out += os.read(master, 1024)
            self.assertIn(b" > ", out)
            return out

        try:
            self.assertIn(b"Nocturne", prompt())
            os.write(master, b"vscan --metrics |>> vsort --by=@la\t\n")
            out = prompt()
            self.assertNotIn(b"E_SCHEMA", out)
            self.assertIn(b"latency_us\tstatus_code", out)
            os.write(master, b"hi\t\n")
            self.assertIn(b"vsort --by <Redacted>", prompt())
            os.write(master, b"exit\n")
            self.assertEqual(child.wait(timeout=20), 0)
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=20)

    def test_preview(self):
        w = Wallet()
        data = [dict.fromkeys(METRICS.names, i) for i in range(100)]
        sample = Sample.capture(Batch.from_rows(METRICS, data))
        self.assertEqual(sample.count, 64)
        cmd = 'vscan --metrics |>> vrel --field=@latency_us --ge=24 --lt=33'
        self.assertEqual(sample.predict(cmd, w), (9, 64))
        self.assertIsNone(sample.predict("vscan |>> vrel --field=@line --ge=0", w))
        self.assertIsNone(sample.predict("vscan --metrics |>> vrel --sum=latency_us", w))
        text = Layout(("a",), frozenset({"a"}))
        self.assertFalse(Sample.capture(Batch.from_rows(text, [{"a": "private"}])).columns)

    def test_mask_equivalence(self):
        rng = random.Random(16)
        for _ in range(96):
            values = [rng.choice((0, MAX, rng.randrange(1000))) for _ in range(64)]
            threshold = rng.choice(values)
            for i, compare in enumerate((int.__eq__, int.__gt__, int.__ge__, int.__lt__), 1):
                mask = evaluator().call("matches64", page(values), i, threshold)
                self.assertEqual(mask, sum(1 << j for j, x in enumerate(values) if compare(x, threshold)))
            table = [rng.randrange(1 << 17) for _ in range(64)]
            wallet, bit = rng.randrange(8192), 1 << rng.randrange(4)
            result = evaluator().call("candidates64", page(table), bit, wallet)
            self.assertEqual(result, sum(1 << j for j, x in enumerate(table)
                                         if (x & bit) and not ((x >> 4) & ~wallet)))


if __name__ == "__main__":
    unittest.main(verbosity=2)

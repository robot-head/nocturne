"""Check reduction binding before attempting to compile a board."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import tomllib
import unittest

from guest_service import WORKER, reduction, worker
from prism_schema import CliDiag
from rv64 import ROOT


class Policy(unittest.TestCase):
    def test_bind(self):
        pipe = reduction('let p = "night"; vscan $p |>> vrel --field=@length --lt=30 --count')
        with worker(pipe) as path:
            source = path.parent/"pipeline"
            manifest = tomllib.loads((path/"Loom.toml").read_text())
            program = tomllib.loads((source/"Loom.toml").read_text())
            self.assertEqual(program["package"]["capability_ceiling"], [])
            self.assertEqual(manifest["package"]["capability_ceiling"], ["Ffi[Worker]"])
            self.assertEqual(set(manifest["vsys"]), {"endpoint"})
            self.assertEqual((path/"sys/endpoint.vsys").read_bytes(),
                             (WORKER/"sys/endpoint.vsys").read_bytes())
            self.assertEqual((source/"data/literal.txt").read_bytes(), b"night")
            self.assertNotIn("night", (source/"src/lib.ves").read_text())
        self.assertFalse(path.exists())

    def test_deny(self):
        for text in ["vscan", "vscan a |> vrel --project=line", "vscan |>> vsort",
                     "vscan |>> vrel --count > sink", "vscan secret\"password\" |> vrel --count"]:
            with self.subTest(text=text), self.assertRaises(CliDiag):
                reduction(text)

    def test_invocation(self):
        with TemporaryDirectory() as tmp:
            script = Path(tmp)/"pipeline.vesh"
            script.write_text('vscan secret"hidden-literal"')
            for options, error in [([], b"E0200"), (["--store", tmp], b"signed machine")]:
                result = subprocess.run([ROOT/"bin/nocturne", "run", "--service", script, *options],
                                        capture_output=True, input=b"", timeout=180)
                self.assertEqual(result.returncode, 2)
                self.assertNotIn(b"hidden-literal", result.stderr)
                self.assertIn(error, result.stderr)
                self.assertFalse(result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)

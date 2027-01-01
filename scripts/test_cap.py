import json
from pathlib import Path
import tempfile
import unittest

from oxbow import Volume, format_volume
from prism_schema import CliDiag
from test_identity import invoke
from vesh_plan import Compiler
from vesh_runtime import Runtime
from wallet import DIRECTORY, RO, Right, Wallet


class Narrow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.image = Path(tmp.name)/"session"
        format_volume(self.image, blocks=48)
        self.fs = self.enterContext(Volume(self.image))
        self.fs.mkdir("work")
        self.w = Wallet.attach(self.fs, "work", DIRECTORY | Right.ADMIN | Right.SYSSTAT)
        self.w.mkdir("src")
        self.w.write("src/a", b"data")
        self.results = []
        self.shell = self.enterContext(Runtime(self.w, lambda s: self.results.append(s.as_bytes())))
        self.shell.run('let cap data = "src"')

    def denied(self, text, code="E_CAP_DENIED"):
        with self.assertRaises(CliDiag) as e:
            self.shell.run(text)
        self.assertEqual(e.exception.code, code)

    def test_stale_plan(self):
        saved = Compiler(self.w).compile("unlink [@cwd=cwd] src/a")
        self.shell.run("cap [@admin=wallet] --rights=3")
        with self.assertRaises(CliDiag):
            self.shell.execute(saved)
        self.assertEqual(self.w.read("src/a"), b"data")

    def test_reduce(self):
        self.shell.run('cap [@admin=wallet] --rights=3; lsd [@cwd=data] a')
        self.assertEqual(json.loads(self.results[0])["rights"], 3)
        self.assertEqual(json.loads(self.results[-1])["size"], 4)
        self.assertEqual(self.shell.wallet.rights, RO)
        self.assertEqual(self.shell.bindings.caps["data"].rights, RO)
        self.denied("unlink [@cwd=data] a")
        self.denied("ps-cap [@sys=supervisor]")
        self.denied("cap [@admin=wallet] --rights=31")

    def test_preflight(self):
        self.denied("cap [@admin=wallet] --rights=3; unlink [@cwd=data] a")
        self.assertEqual(self.shell.wallet.rights, self.w.rights)
        self.denied("cap [@admin=wallet] --rights=8191")
        self.denied("cap [@admin=wallet] --rights=2")
        self.denied("cap [@admin=wallet] --rights=1 |> vwire", "E_EFFECT")
        self.denied("try { cap [@admin=wallet] --rights=0 }", "E_EFFECT")
        self.denied("spawn j = vscan within 1s; cap [@admin=wallet] --rights=0; cancel_job j",
                    "E_EFFECT")
        self.shell.run("try --preview stash { unlink [@cwd=data] a }")
        self.denied("cap [@admin=wallet] --rights=0", "E_EFFECT")
        self.shell.run("discard stash")
        self.assertEqual(self.w.read("src/a"), b"data")

    def test_late_failure_and_zero(self):
        self.denied("cap [@admin=wallet] --rights=515; lsd [@cwd=data] missing", "E_MISSING")
        self.assertEqual(self.shell.bindings.caps["data"].rights, RO)
        self.denied("unlink [@cwd=data] a")
        self.shell.run("cap [@admin=wallet] --rights=0")
        self.assertIsNone(self.shell.mount)
        self.denied("lsd [@cwd=data] a")
        self.denied("walk [@cwd=cwd]")

    def test_direct(self):
        result = invoke("prism", "--admin", "--sys", "cap", "--rights=64")
        self.assertEqual(json.loads(result)["rights"], 64)
        self.assertEqual(invoke("prism", "--admin", "cap", "--rights=64", status=2), b"")
        self.assertEqual(invoke("prism", "cap", "--rights=0", status=2), b"")


if __name__ == "__main__":
    unittest.main(verbosity=2)

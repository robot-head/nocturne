"""Typed Vesh/Linux boundaries, service attenuation, inactive history and cancellation."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from aegis_vm import Result, capture
from oxbow import Volume, format_volume
from prism_schema import CliDiag
from vesh_complete import candidates
from vesh_history import History
from vesh_plan import Compiler, LINUX_LINES
from vesh_runtime import Runtime, Stopped
from wallet import DIRECTORY, RO, Right, Wallet


class Loop:
    status = 0
    payload = None
    calls = 0

    def execute(self, argv, *, stdin, project, checkpoint):
        self.calls += 1
        checkpoint()
        self.project = project
        self.argv = argv
        self.stdin = bytes(stdin)
        return Result(self.status, self.stdin if self.payload is None else self.payload, b"private")


class Stages(unittest.TestCase):
    def setUp(self):
        self.box = Loop()
        tmp = Path(self.enterContext(TemporaryDirectory()))
        format_volume(tmp/"volume")
        self.fs = self.enterContext(Volume(tmp/"volume"))
        self.fs.mkdir("work")
        self.fs.write("work/input", b"source")
        self.fs.write("sibling", b"not granted")
        self.wallet = Wallet.attach(self.fs, "work", Right.DEVBOX | DIRECTORY | Right.ADMIN)
        self.history = History()
        self.all = []
        self.input = b"WARN one\nok\nWARN two\n"
        self.r = self.enterContext(Runtime(
            self.wallet, lambda s: self.all.append(s.as_bytes()), stdin=lambda: self.input,
            services=SimpleNamespace(devbox=self.box), history=self.history))

    def test_typed(self):
        self.r.run('vscan WARN |~> crucible exec -- jq --raw-output .msg |>> vrel --count')
        self.assertEqual(self.all, [b'{"count":2}\n'])
        self.assertEqual(self.box.argv, ("jq", "--raw-output", ".msg"))
        self.assertEqual(len(self.box.stdin.splitlines()), 2)
        self.assertIsNone(self.box.project)
        for val in (b"jq", b".msg", b"WARN", b"raw-output"):
            self.assertNotIn(val, self.history.render())
        self.box.payload = b"\xc3\xa9\n\nabc"
        self.r.run("crucible exec -- test |>> vwire")
        self.assertEqual(json.loads(self.all[-1]), [
            dict(line=1, offset=0, text="é"), dict(line=2, offset=3, text=""),
            dict(line=3, offset=4, text="abc")])
        self.box.payload = b"a\n"*(LINUX_LINES.capacity()+1)
        self.r.run("crucible exec -- test |>> vrel --count")
        self.assertEqual(json.loads(self.all[-1]), {"count": LINUX_LINES.capacity()+1})

    def test_rights(self):
        cmd = 'crucible exec -- prog'
        for rights in (Right.STORE, Right(0), Right.KEY, Right.NETWORK):
            with self.assertRaises(CliDiag):
                Compiler(Wallet(rights)).compile(cmd)
        self.r.run('crucible [@cwd=cwd] exec -- prog')
        self.assertEqual(self.box.project.directory.rights, RO)
        self.assertEqual(set(self.box.project.initial), {b"input"})
        self.r.run("cap [@admin=wallet] --rights=3")
        with self.assertRaises(CliDiag):
            self.r.run(cmd)
        self.assertEqual(self.box.calls, 1)

    def test_completion(self):
        self.assertEqual(candidates("cru", Wallet(Right.STORE)), [])
        self.assertEqual(candidates("cru", self.wallet), ["crucible"])
        self.assertEqual(candidates("vscan x |~> cru", self.wallet), ["crucible"])
        self.assertEqual(candidates("crucible e", self.wallet), ["exec"])
        self.assertEqual(candidates("crucible exec ", self.wallet), ["--"])
        self.assertEqual(candidates("crucible exec -- ", self.wallet), [])
        self.assertIn("vrel", candidates("crucible exec -- cat |>> ", self.wallet))
        self.assertEqual(self.box.calls, 0)

    def test_preflight(self):
        for text in ("crucible exec", "crucible exec --", "crucible exec prog",
                     'crucible exec "--" prog', 'crucible exec -- prog secret"x"',
                     "crucible [@net=api_grant] exec -- prog", "crucible [@cwd=bad] exec -- prog",
                     "vscan WARN |> crucible exec -- prog", "vscan WARN |>> crucible exec -- prog"):
            with self.assertRaises(CliDiag, msg=text):
                self.r.run(text)
        self.assertEqual(self.box.calls, 0)

    def test_boundary(self):
        self.box.payload = b"\x1b[2J"
        with self.assertRaises(CliDiag):
            self.r.run("crucible exec -- test")
        self.box.status = 7
        self.r.run("crucible exec -- test !> vwire")
        self.assertEqual(json.loads(self.all[-1])[0]["code"], "E_LINUX")
        self.assertNotIn(b"private", self.all[-1])

    def test_cancel(self):
        steps = 0
        def check():
            nonlocal steps
            steps += 1
            if steps >= 2:
                raise Stopped("E_CANCEL", 0, "test cancellation")
        with self.assertRaises(Stopped):
            capture(["sleep", "5"], 10, check)
        self.assertEqual(steps, 2)


if __name__ == "__main__":
    unittest.main()

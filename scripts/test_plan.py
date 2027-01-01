"""Run whole-script checks before any files or service requests are dispatched."""
import tempfile
from pathlib import Path
import unittest

from oxbow import Volume, format_volume
from prism_schema import CliDiag, Value
from vesh_plan import BYTES, Compiler, DIAGNOSTICS, DIR_ROWS, MATCH, Pair
from wallet import DIRECTORY, RO, Right, Wallet


class Plan(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        image = Path(tmp.name)/"disk"
        format_volume(image, blocks=64)
        self.fs = Volume(image)
        self.addCleanup(self.fs.close)
        self.fs.mkdir("home")
        self.w = Wallet.attach(self.fs, "home", DIRECTORY | Right.NETWORK)
        self.w.mkdir("src")
        self.w.mkdir("dst")

    def parse(self, text):
        return Compiler(self.w).compile(text).body

    def error(self, text, code):
        with self.assertRaises(CliDiag) as cm:
            self.parse(text)
        self.assertEqual(cm.exception.code, code, text)
        return cm.exception

    def test_bindings(self):
        pipe, = self.parse('let cap d = path"src"; let key = "@size"; '
                           'walk [@cwd=d] |> vrel --sum=$key')
        stage, total = pipe.stages
        self.assertEqual(stage.wallet.rights, RO)
        self.assertEqual(stage.wallet._cwd.inode, self.w.stat("src").inode)
        self.assertEqual(total.args, {"sum": "size"})
        self.assertEqual(total.output.names, ("sum",))
        self.assertIsNone(total.wallet)
        self.error('let cap z = path"../"; walk [@cwd=z]', "E_PATH")
        self.error('let cap z = "missing"; walk [@cwd=z]', "E_CAP_DENIED")
        self.error('let cap z = "src"; lsd [@cwd=z] $z', "E_BIND")
        self.error('walk [@cwd="src"]', "E_CAP_DENIED")
        self.error('walk [@cwd=d]', "E_CAP_DENIED")
        self.error('walk [@cwd=cwd,@cwd=cwd]', "E_CAP_DENIED")
        self.error('walk', "E_CAP_DENIED")
        self.error('walk [@cwd=cwd] |> vrel --sum=path', "E_SCHEMA")
        self.error('walk [@cwd=cwd] |> vrel --sum=absent', "E_SCHEMA")
        self.error('walk [@cwd=cwd] |> vscan', "E_SCHEMA")
        self.error('walk [@cwd=cwd] < "a"', "E_SCHEMA")
        self.error('vwire [@cwd=cwd]', "E_CAP_DENIED")
        self.error('sysinfo !> vscan', "E_SCHEMA")
        self.error('sysinfo |>> vwire', "E_SCHEMA")

    def test_projection(self):
        pipe, = self.parse('let cap a = "src"; let cap b = path"dst"; '
                           'cp-ref [@cwd=a,@dir(+lookup,+create)=b] a b')
        stage, = pipe.stages
        self.assertEqual(stage.wallet.rights, RO)
        self.assertEqual(stage.destination.rights, Right.LOOKUP | Right.CREATE)
        self.assertEqual(stage.destination._cwd.path, b"home/dst")
        for mask in ("+read", "+admin", "+lookup,+read,+create", "+lookup,+read,+read"):
            self.error(f"walk [@dir({mask})=cwd]", "E_CAP_DENIED")
        pipe, = self.parse('unlink [@dir(+lookup,+unlink)=cwd] "-rf"')
        self.assertEqual(pipe.stages[0].args["arg_name"], "-rf")
        self.assertFalse(pipe.stages[0].wallet.rights & Right.READ)
        self.error('unlink [@dir(+lookup,+unlink)=cwd] glob(in cwd, "*")', "E_CAP_DENIED")
        self.error('unlink [@cwd=cwd] glob(in src, "*")', "E_CAP_DENIED")
        pipe, = self.parse('unlink [@cwd=cwd] glob(in cwd, "-*")')
        self.assertEqual(pipe.stages[0].args["arg_name"], Value("-*", glob=True))
        self.error('let x = ""; unlink [@cwd=cwd] $x', "E_PATH")

    def test_secret(self):
        secret = 'let token = secret"confidential"; '
        pipe, = self.parse(secret+'fetch [@net=api_grant] --token=$token "https://example.org"')
        stage, = pipe.stages
        self.assertEqual(stage.wallet.rights, Right.NETWORK)
        self.assertTrue(stage.args["token"].secret)
        self.assertNotIn("confidential", repr(stage.args))
        for bad in ("vscan $token", 'fetch [@net=api_grant] --token="confidential" url',
                    "walk [@cwd=cwd] $token"):
            e = self.error(secret+bad, "E0200")
            self.assertNotIn("confidential", repr(e))
        self.error("fetch [@net=other] any", "E_CAP_DENIED")
        self.error("try { fetch [@net=api_grant] any }", "E_EFFECT")

    def test_jobs(self):
        create = "spawn j = walk [@cwd=cwd] within 500.ms(); "
        job, pipe = self.parse(create+"await_job j |> vrel --sum=size")
        self.assertEqual(job.milliseconds, 500)
        self.assertEqual(pipe.stages[0].output, DIR_ROWS)
        self.assertEqual(self.error(create, "E0302").at, 0)
        self.error(create+"cancel_job j; await_job j", "E0303")
        self.error(create+"try { await_job j }", "E0402")
        self.error("try { "+create+"}", "E0402")
        self.error("try { "+create+"adopt_daemon j }", "E0402")
        self.parse("try { "+create+"cancel_job j }")
        self.parse(create+"adopt_daemon j")
        self.error('spawn j = unlink [@cwd=cwd] x within 1s; adopt_daemon j', "E_EFFECT")
        self.parse((create+"cancel_job j; ")*65)

    def test_dataflow(self):
        pipe, = self.parse('vscan --metrics |>> vrel --field=@latency_us --ge=30 '
                           '--project="service_id,latency_us" |>> vsort --by=@latency_us '
                           '--reverse < path"logs" >> "report"')
        self.assertEqual((pipe.read, pipe.write, pipe.append), (b"logs", b"report", True))
        self.assertEqual(pipe.stages[-1].output.names, ("service_id", "latency_us"))
        self.assertEqual(pipe.output, BYTES)
        pipe, = self.parse('fork { a => vscan a, b => vscan b } join pair |>> vrel --join=line')
        self.assertEqual(pipe.stages[0].output, Pair(MATCH, MATCH))
        self.assertIn("right_offset", pipe.output.names)
        pipe, = self.parse('vscan a |> fork { vtop, vtop --tail } join concat !> vwire')
        self.assertEqual(pipe.stages[-1].source, DIAGNOSTICS)
        self.error("fork { vscan, vwire } join concat", "E_SCHEMA")
        self.error("fork { x => vscan, x => vscan } join concat", "E_BIND")
        self.error("fork { unlink [@cwd=cwd] a, unlink [@cwd=cwd] b } join concat", "E_EFFECT")
        self.error("vscan a |> vrel --field=x --eq=2", "E_SCHEMA")
        self.error("vpatch --width=1 --offset=1 --value=256", "E1599")
        self.error("vscan a |> vwire --offset=1", "E_SCHEMA")
        self.error("vscan --threads=999 a", "E1599")
        self.error('prism sysinfo; x |', "E_SYNTAX")
        self.error('let x = "a"; let x = "b"', "E_BIND")
        self.error('let x = "q"; try { let y = "q" }; vscan $y', "E_BIND")
        self.parse('try --preview one { walk [@cwd=cwd] } on_fail { sysinfo }; '
                   'try --stack one two { walk [@cwd=cwd] }; diff two; commit two 0 3')

    def test_direct(self):
        program = Compiler(self.w).direct("vscan", ["--threads", "2", "--", "--other"])
        self.assertEqual(program.body[0].stages[0].args, dict(threads=2, arg_needle="--other"))
        self.assertEqual(Compiler(self.w).direct("walk", []).body[0].stages[0].wallet.rights, RO)
        with self.assertRaises(CliDiag):
            Compiler(Wallet()).direct("walk", [])
        with self.assertRaises(CliDiag):
            Compiler(self.w).direct("fetch", ["--token=plain", "x"])
        for name in ("walk", "vscan", "unlink"):
            cmd = Compiler(Wallet()).direct(name, ["--help"]).body[0].stages[0]
            self.assertEqual((cmd.name, cmd.args["tool"]), ("help", name))


if __name__ == "__main__":
    unittest.main(verbosity=2)

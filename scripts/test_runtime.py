"""Transactional and concurrent Vesh integration over a file-backed Oxbow volume."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from oxbow import Volume, format_volume
from prism_schema import CliDiag
from vesh_runtime import Runtime
from wallet import DIRECTORY, Wallet


class Execution(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name)/"disk"
        format_volume(path, blocks=128)
        self.fs = Volume(path)
        self.addCleanup(self.fs.close)
        self.fs.mkdir("home")
        self.w = Wallet.attach(self.fs, "home", DIRECTORY)
        self.w.mkdir("src")
        self.w.mkdir("out")
        self.w.write("src/a", b"alpha")
        self.w.write("src/b", b"beta")
        self.output = []
        self.stdin = b"one one\ntwo\n"
        self.r = self.enterContext(Runtime(self.w, self.collect, stdin=lambda: self.stdin))
        self.r.run('let cap src = path"src"; let cap out = "out"')

    def collect(self, stream):
        self.output.append(stream.as_bytes())

    def run_script(self, script):
        self.output.clear()
        self.r.run(script)
        return [json.loads(line) for s in self.output for line in s.splitlines()]

    def fails(self, text, code):
        with self.assertRaises(CliDiag) as failure:
            self.r.run(text)
        self.assertEqual(failure.exception.code, code, text)

    def test_preflight(self):
        original = self.fs.generation
        self.fails('unlink [@cwd=src] a; walk [@cwd=src] |> vrel --sum=n', 'E_SCHEMA')
        self.fails('unlink [@cwd=src] a; walk', 'E_CAP_DENIED')
        self.fails('unlink [@cwd=src] a; spawn j = vscan within 1s', 'E0302')
        self.fails('unlink [@cwd=src] a; vscan --threads=300', 'E1599')
        self.assertEqual(self.w.read("src/a"), b"alpha")
        self.assertEqual(self.fs.generation, original)

    def test_data_and_diagnostics(self):
        self.assertEqual(self.run_script("vscan one |>> vrel --count"), [{"count": 2}])
        self.assertEqual(self.run_script("vscan one |> vtop --limit=1 |~> vscan length")[0]["length"], 6)
        self.assertEqual(self.run_script("vscan one !> vwire"), [[]])
        err = self.run_script("vscan --metrics |>> vrel --sum=latency_us !> vwire")[0][0]
        self.assertEqual((err["code"], err["capability"]), ("E_WIRE_CORRUPT", "Redacted"))
        self.assertEqual(self.run_script("lsd [@cwd=src] absent !> vrel --project=code"),
                         [{"code": "E_MISSING"}])
        self.assertEqual(self.run_script('vscan |> fork { vtop --limit=1, vtop --tail } join concat '
                                         '|>> vrel --sum=length'), [{"sum": 17}])
        pairs = self.run_script('fork { a => vscan one, b => vscan one } join pair '
                                '|>> vrel --join=line')
        self.assertEqual([(p["offset"], p["right_offset"]) for p in pairs],
                         [(0, 0), (0, 4), (4, 0), (4, 4)])
        self.fails("vscan --metrics |> vtop", "E_WIRE_CORRUPT")

    def test_redirection(self):
        data = b"3,12,41,200,2,8\n4,12,30,200,2,9\n5,14,42,404,1,7\n"
        self.w.write("metrics", data)
        plan = ('vscan --metrics --threads=3 |>> vrel --field=@latency_us --ge=40 '
                '--project="service_id,latency_us" |>> vsort --by=@latency_us --reverse '
                '< path"metrics"')
        self.assertEqual(self.run_script(plan),
                         [dict(service_id=14, latency_us=42), dict(service_id=12, latency_us=41)])
        self.r.run(plan+' > path"out/result"')
        self.r.run('vwire --format=raw < "src/a" >> "out/result"')
        self.assertTrue(self.w.read("out/result").endswith(b"\nalpha"))
        self.fails('vscan --metrics < "src/a" > "out/new"', "E_WIRE_CORRUPT")
        with self.assertRaises(FileNotFoundError):
            self.w.read("out/new")
        self.r.run('vpatch --offset=1 --width=1 --value=120 < "src/a" > "src/a"')
        self.assertEqual(self.w.read("src/a"), b"axpha")

    def test_rollback(self):
        base = self.fs.generation
        self.fails('try { unlink [@cwd=src] a; walk [@cwd=src] missing }', "E_MISSING")
        self.assertEqual(self.fs.generation, base)
        self.assertFalse(self.output)
        self.assertEqual(self.run_script('try { unlink [@cwd=src] a; vscan --metrics } '
                                         'on_fail { walk [@cwd=src] |> vrel --sum=size }'),
                         [{"sum": 9}])
        self.r.run('try { cp-ref [@cwd=src] a c; try { xmv [@cwd=src] c d }; '
                   'unlink [@cwd=src] b }')
        self.assertEqual(self.w.read("src/d"), b"alpha")
        self.assertEqual(self.fs.generation, base+1)
        err = self.run_script('unlink [@cwd=src] d |~> vscan --metrics !> vwire')[0][0]
        self.assertEqual(err["code"], "E_WIRE_CORRUPT")
        self.assertEqual(self.w.read("src/d"), b"alpha")
        self.assertEqual(self.fs.generation, base+1)
        self.assertFalse(self.fs._leases)

    def test_preview_stack(self):
        info, = self.run_script('try --preview first { cp-ref [@cwd=src] a c }')
        self.assertEqual(info["changes"][0]["new"], "src/c")
        info, = self.run_script('try --stack first second { xmv [@cwd=src] c d }')
        self.assertEqual(info["changes"][0]["old"], "src/c")
        with self.assertRaises(FileNotFoundError):
            self.w.read("src/d")
        self.fails("commit first", "E_IO")
        self.r.run("commit second")
        self.assertEqual(self.run_script("diff first")[0]["changes"][0]["new"], "src/d")
        self.r.run("commit first")
        self.assertEqual(self.w.read("src/d"), b"alpha")
        info, = self.run_script('try --preview p { unlink [@cwd=src] a; unlink [@cwd=src] b }')
        slot = next(x["slot"] for x in info["changes"] if x["old"] == "src/b")
        self.r.run(f"commit p {slot}")
        self.assertEqual(self.w.read("src/a"), b"alpha")
        with self.assertRaises(FileNotFoundError):
            self.w.read("src/b")
        self.r.run('try --preview stale { unlink [@cwd=src] a }')
        self.w.write("out/z", b"z")
        self.fails("commit stale", "E_STALE")
        self.r.run("discard stale")
        self.assertFalse(self.fs._leases)

    def test_undo(self):
        removed, = self.run_script("unlink [@cwd=src] a")
        self.assertEqual(removed["undo"], self.fs.generation)
        self.r.run(f'vesh undo {removed["undo"]}')
        self.assertEqual(self.w.read("src/a"), b"alpha")
        self.fails(f'undo {removed["undo"]}', "E_INPUT")
        self.w.write("src/--flag", b"sample")
        self.r.run('scrub [@cwd=src] glob(in src, "-*")')
        with self.assertRaises(FileNotFoundError):
            self.w.read("src/--flag")

    def test_disjoint_speculation(self):
        outputs = self.run_script("cp-ref [@cwd=src] a c; walk [@cwd=out] |> vrel --count")
        self.assertEqual(outputs[-1], dict(count=0))
        self.assertEqual(self.r.speculations, 1)
        self.r.run("unlink [@cwd=src] c; walk [@cwd=cwd]")
        self.assertEqual(self.r.speculations, 1)
        self.output.clear()
        self.fails("unlink [@cwd=src] missing; walk [@cwd=out] |> vrel --count", "E_MISSING")
        self.assertFalse(self.output)
        self.assertFalse(self.fs._leases)

    def test_job_custody(self):
        spawn = "spawn j = unlink [@cwd=src] a within 2s; "
        self.r.run(spawn+"cancel_job j")
        self.assertEqual(self.w.read("src/a"), b"alpha")
        self.r.run(spawn+"await_job j")
        with self.assertRaises(FileNotFoundError):
            self.w.read("src/a")
        spawn = "spawn j = unlink [@cwd=src] b within 2s; "
        self.fails(spawn+"cp-ref [@cwd=src] b q; await_job j", "E_STALE")
        self.fails(spawn+"walk [@cwd=src] missing; await_job j", "E_MISSING")
        self.assertEqual(self.w.read("src/b"), b"beta")
        self.assertFalse(self.fs._leases)
        self.assertFalse(self.r.jobs)
        self.r.run("spawn bg = lsd [@cwd=src] within 2s; adopt_daemon bg")
        self.assertEqual(len(self.r.daemons), 1)

    def test_deadline(self):
        import vesh_runtime
        clock = iter((0, 1000001))
        with patch.object(vesh_runtime, "monotonic_ns", lambda: next(clock)):
            self.fails("spawn j = unlink [@cwd=src] a within 1ms; await_job j", "E_TIMEOUT")
        self.assertEqual(self.w.read("src/a"), b"alpha")
        self.assertFalse(self.fs._leases)

    def test_no_input_re_evaluation(self):
        self.w.write("src/--delete", b"xx")
        self.r.run('let value = "--delete"; unlink [@cwd=src] $value')
        self.assertEqual(self.w.read("src/a"), b"alpha")
        with self.assertRaises(FileNotFoundError):
            self.w.read("src/--delete")


if __name__ == "__main__":
    unittest.main(verbosity=2)

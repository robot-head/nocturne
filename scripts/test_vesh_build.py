"""Differential tests for the standalone service and the exported page ABI."""
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest

from native import Library
from prism_schema import CliDiag
from vesh_build import EXPORT, ROOT, TARGETS, build, plan, specialize

HOST = platform.machine()
SHELL = ROOT/"bin/vesh"
MAX = (1 << 64) - 1


def run(args, raw=b"", status=0):
    p = subprocess.run(args, input=raw, capture_output=True, timeout=900)
    if p.returncode != status:
        raise AssertionError((p.returncode, p.stderr[-500:]))
    return p.stdout


class Services(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.out = self.home/"program"

    def compare(self, text, cases):
        source = self.home/"source.vesh"
        source.write_text(text)
        self.assertEqual(run([SHELL, "--build", source, "-o", self.out]), b"")
        self.assertEqual(self.out.stat().st_mode & 0o777, 0o700)
        source.unlink()
        for raw in cases:
            expected = run([SHELL, "-c", text], raw)
            self.assertEqual(run([self.out], raw), expected)
        return self.out

    def test_lines(self):
        self.compare('vscan |> vrel --project="line,length,offset"',
                     [b"", b"\n", b"\r\nlast\r", b"\xff"*4095 + b"\r\n\n\x00", b"\n"*4096])

    def test_literal(self):
        text = 'let pattern = "aba"; vscan $pattern |>> vrel --field=@line --ge=2 |> vrel --count --sum=offset'
        self.compare(text, [b"", b"aba\n" + b"x"*4091 + b"ababa", b"\n" + b"aba"*50])

    def test_telemetry(self):
        text = ('vscan --metrics |>> vrel --field=@latency_us --gt=17 --project="latency_us,service_id"'
                ' |>> vrel --field=@service_id --lt=9 --count --sum=latency_us')
        first = b"0,1,18446744073709551615,3,4,5\r\n"
        rest = b"".join(f"{n},{n%11},{n},3,4,5\n".encode() for n in range(521))
        exe = self.compare(text, [b"", first+rest, rest.rstrip(), b"0"*4087 + first])
        for bad in (b"\n", first+b",", b"1,2,3,4,5,6\r", b"18446744073709551616,2,3,4,5,6",
                    b"0"*1048576+b",2,3,4,5,6"):
            self.assertEqual(run([exe], bad, status=2), b"")

    def test_object(self):
        build('vscan "aa" |>> vrel --count', self.out, HOST, relocatable=True)
        self.assertEqual(self.out.stat().st_mode & 0o777, 0o600)
        lib = self.home/"stream.so"
        run([os.environ.get("CC", "cc"), "-shared", "-Wl,-z,defs", self.out, "-o", lib])
        module = Library.open(lib, "service", EXPORT)
        state = bytearray(128)
        dst = bytearray(64)

        def feed(raw, last=0):
            return module.call("feed", raw, last, state, dst)

        self.assertEqual(feed(b"a"*4097), MAX)
        self.assertEqual(feed(b"ab", 2), MAX)
        self.assertFalse(any(state))
        for raw in (b"a", b"a", b"", b"a", b"ba", b"a"):
            self.assertEqual(feed(raw), 0)
        length = feed(b"", 1)
        self.assertEqual(dst[:length], b'{"count":3}\n')
        self.assertEqual(feed(b"", 1), MAX)
        state[:] = bytes(128)
        self.assertEqual(module.call("feed", b"aa", 1, state, bytearray(2)), MAX)
        self.assertEqual(feed(b"aa"), MAX)

    def test_closed(self):
        for text in ('', 'exit', 'vscan; vscan', 'spawn j = vscan within 1s; await_job j',
                     'try { vscan }', 'vscan --threads=2', 'vscan |> vsort', 'vscan < foo',
                     'vscan > out', 'vscan !> vrel --count', 'vscan |>> vrel --group=line --count',
                     'vscan |>> vrel --count |>> vrel --count', 'vscan |>> vrel --sum=unknown',
                     'fetch [@net=api_grant] "https://example.org"', 'vscan secret"do-not-store"'):
            with self.subTest(text=text), self.assertRaises(CliDiag):
                plan(text)
        secret = self.home/"secret.vesh"
        secret.write_text('vscan secret"do-not-store"')
        p = subprocess.run([SHELL, "--build", secret, "-o", self.out],
                           capture_output=True, timeout=180)
        self.assertEqual(p.returncode, 2)
        self.assertNotIn(b"do-not-store", p.stdout+p.stderr)
        self.assertFalse(self.out.exists())

    def test_no_interpolation(self):
        pkg = self.home/"package"
        specialize('let x = "--help; vscan π"; vscan $x', pkg)
        self.assertNotIn("--help", (pkg/"src/lib.ves").read_text())
        self.assertEqual((pkg/"data/literal.txt").read_text(), "--help; vscan π")

    def test_no_overwrite(self):
        source = self.home/"input"
        source.write_text("vscan")
        self.out.symlink_to(source)
        self.assertEqual(run([SHELL, "--build", source, "-o", self.out], status=1), b"")
        self.assertTrue(self.out.is_symlink())
        self.assertEqual(source.read_text(), "vscan")

    def test_targets(self):
        source = 'vscan --metrics |>> vrel --field=@latency_us --gt=20 --sum=latency_us --count'
        raw = b'9,3,42,200,4,5\r\n11,3,20,404,2,9\n' * 11
        expected = run([SHELL, "-c", source], raw)
        for arch, (_, _, machine) in TARGETS.items():
            with self.subTest(arch=arch):
                output = self.home/arch
                build(source, output, arch)
                binary = output.read_bytes()
                self.assertEqual(struct.unpack_from("<HH", binary, 16), (2, machine))
                offset, = struct.unpack_from("<Q", binary, 32)
                size, count = struct.unpack_from("<HH", binary, 54)
                kinds = {struct.unpack_from("<I", binary, offset+i*size)[0] for i in range(count)}
                self.assertTrue(1 in kinds and kinds.isdisjoint({2, 3}))
                qemu = shutil.which("qemu-"+arch)
                if arch == HOST or qemu:
                    args = [output] if arch == HOST else [qemu, output]
                    self.assertEqual(run(args, raw), expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)

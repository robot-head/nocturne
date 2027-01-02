"""Optional comparison against a locally supplied static musl distribution."""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from aegis_elf import DATA, run
from aegis_image import Image
from aegis_unpack import Unpacker
from aegis_vm import Result, TARGET
from astral_store import Store
from capsule import TARGETS
from rv64 import ROOT, zig
from test_aegis_vm import fixture

PACKAGES = {"x86_64": "amd64", "aarch64": "arm64", "rv64": "riscv64"}


def build(work, name, base, *, uring=None, threads=False):
    arch = TARGET[name][0]
    usr = base/PACKAGES[name]/"usr"
    libraries = usr/"lib"/(arch+"-linux-musl")
    include = usr/"include"/(arch+"-linux-musl")
    source = "liburing" if uring else "threads" if threads else "musl"
    obj = work/(source+".o")
    headers, libs = [], []
    if uring:
        prefix = uring/PACKAGES[name]/"usr"
        headers = ["-I", prefix/"include"]
        libs = [prefix/"lib"/(arch+"-linux-gnu")/"liburing.a"]
        if arch == "riscv64":
            # Debian's liburing uses the LP64D __clzdi2 runtime helper.
            libs.append(prefix/"lib/gcc/riscv64-linux-gnu/14/libgcc.a")
    subprocess.run([*zig(), "cc", "-target", arch+"-linux-musl", "-fno-pic",
                    "-I", include, *headers, "-Oz", "-g0", "-c", ROOT/"tests/aegis-linux"/(source+".c"),
                    "-o", obj], check=True)
    program = work/source
    subprocess.run([*zig(), "ld.lld", "-m", TARGETS[arch][2], "-static", "--no-relax",
                    "-T", DATA/"linux.ld", "-z", "max-page-size=16384", libraries/"crt1.o",
                    libraries/"crti.o", obj, *libs, libraries/"libc.a", libraries/"crtn.o", "-o", program],
                   check=True)
    return program


@unittest.skipUnless(os.environ.get("AEGIS_MUSL_ROOT"), "set AEGIS_MUSL_ROOT to test static musl")
class Musl(unittest.TestCase):
    def test_threads(self):
        base = Path(os.environ["AEGIS_MUSL_ROOT"])
        expected = Result(0, b"thread joined\n", b"")
        with Unpacker() as guest:
            for name in PACKAGES:
                with self.subTest(arch=name), TemporaryDirectory() as tmp:
                    directory = Path(tmp)
                    program = build(directory, name, base, threads=True)
                    emulator = "qemu-"+TARGET[name][0]
                    if shutil.which(emulator):
                        native = subprocess.run([emulator, program], capture_output=True, timeout=10)
                        self.assertEqual(Result(native.returncode, native.stdout, native.stderr), expected)
                    root = fixture(directory, guest, name, program.read_bytes(), tier=1)
                    with Store(directory/"store") as store:
                        img = Image(store, root.hex(), tiers=1)
                        for large in ([False, True] if name == "aarch64" else [False]):
                            self.assertEqual(run(img, arm16=large), expected)

    @unittest.skipUnless(os.environ.get("AEGIS_URING_ROOT"), "set AEGIS_URING_ROOT to test liburing")
    def test_liburing(self):
        data = b"Nocturne"
        expected = Result(0, b"".join(data[i:i+4] for i in range(5)), b"")
        base = Path(os.environ["AEGIS_MUSL_ROOT"])
        uring = Path(os.environ["AEGIS_URING_ROOT"])
        with Unpacker() as guest:
            for name in PACKAGES:
                with self.subTest(arch=name), TemporaryDirectory() as tmp:
                    directory = Path(tmp)
                    program = build(directory, name, base, uring=uring)
                    root = fixture(directory, guest, name, program.read_bytes(), tier=1,
                                   extra=(("example.txt", data, 0o444),))
                    with Store(directory/"store") as store:
                        img = Image(store, root.hex(), tiers=1)
                        for large in ([False, True] if name == "aarch64" else [False]):
                            self.assertEqual(run(img, [], files=["/example.txt"], arm16=large), expected)

    def test_program(self):
        data = b"World\n"
        expected = Result(29, b"musl hello World\n", b"tls ok\n")
        base = Path(os.environ["AEGIS_MUSL_ROOT"])
        with Unpacker() as guest:
            for name in PACKAGES:
                with self.subTest(arch=name), TemporaryDirectory() as tmp:
                    directory = Path(tmp)
                    program = build(directory, name, base)
                    emulator = "qemu-"+TARGET[name][0]
                    if shutil.which(emulator):
                        native = subprocess.run([emulator, program, "hello"], input=data,
                                                capture_output=True, timeout=10)
                        self.assertEqual(Result(native.returncode, native.stdout, native.stderr), expected)
                    root = fixture(directory, guest, name, program.read_bytes(), tier=1,
                                   extra=(("example.txt", data, 0o444),))
                    with Store(directory/"store") as store:
                        img = Image(store, root.hex(), tiers=1)
                        self.assertEqual(run(img, ["hello"], stdin=data), expected)
                        self.assertEqual(run(img, ["hello", "/example.txt"],
                                             files=["/example.txt"]), expected)
                        if name == "aarch64":
                            self.assertEqual(run(img, ["hello"], stdin=data, arm16=True), expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)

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


def build(work, name, base):
    arch = TARGET[name][0]
    usr = base/PACKAGES[name]/"usr"
    libraries = usr/"lib"/(arch+"-linux-musl")
    include = usr/"include"/(arch+"-linux-musl")
    obj = work/"musl.o"
    subprocess.run([*zig(), "cc", "-target", arch+"-linux-musl", "-nostdlib", "-fno-pic",
                    "-I", include, "-Oz", "-g0", "-c", ROOT/"tests/aegis-linux/musl.c",
                    "-o", obj], check=True)
    program = work/"musl"
    subprocess.run([*zig(), "ld.lld", "-m", TARGETS[arch][2], "-static", "--no-relax",
                    "-T", DATA/"linux.ld", "-z", "max-page-size=16384", libraries/"crt1.o",
                    libraries/"crti.o", obj, libraries/"libc.a", libraries/"crtn.o", "-o", program],
                   check=True)
    return program


@unittest.skipUnless(os.environ.get("AEGIS_MUSL_ROOT"), "set AEGIS_MUSL_ROOT to test static musl")
class Musl(unittest.TestCase):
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

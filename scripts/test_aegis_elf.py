"""Exercise the Linux ABI in real emulators, with a signed Tier 1 fixture."""
from pathlib import Path
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest

import aegis_elf as sentry
from aegis_image import Image
from aegis_unpack import Unpacker
from aegis_vm import Result, TARGET
from astral_store import Store
from capsule import TARGETS
from rv64 import ROOT, zig
from test_aegis_vm import fixture


def program(work, arch):
    objects = []
    for source in ("start.S", "linux.c"):
        obj = work/(source+".o")
        subprocess.run([*zig(), "cc", "-target", arch+"-linux-gnu", "-Oz", "-g0",
                        "-nostdlib", "-fno-stack-protector", "-ffreestanding", "-fno-pic", "-c",
                        ROOT/"tests/aegis-linux"/source, "-o", obj], check=True)
        objects.append(obj)
    elf = work/"linux"
    subprocess.run([*zig(), "ld.lld", "-m", TARGETS[arch][2], "-static", "--no-relax",
                    "-T", sentry.DATA/"linux.ld", "-z", "max-page-size=16384", *objects, "-o", elf],
                   check=True)
    return elf


class Linux(unittest.TestCase):
    def test_malformed(self):
        with TemporaryDirectory() as tmp:
            raw = program(Path(tmp), "x86_64").read_bytes()
        self.assertGreater(sentry.layout("x86_64", raw).entry, 0x400000)
        for off, fmt, value in ((0, "B", 1), (4, "B", 1), (5, "B", 2), (16, "H", 3), (18, "H", 183),
                                (24, "Q", 0x520000), (56, "H", 17), (64, "I", 3), (68, "I", 7),
                                (72, "Q", 2**64-1), (96, "Q", len(raw)+1), (104, "Q", 0x100001),
                                (112, "Q", 3), (120, "I", 2), (136, "Q", 0x400000),
                                (236, "I", 7)):
            with self.subTest(off=off):
                bad = bytearray(raw)
                struct.pack_into("<"+fmt, bad, off, value)
                with self.assertRaises(ValueError):
                    sentry.layout("x86_64", bytes(bad))
        for end in (0, 64, 119, 288):
            with self.assertRaises(ValueError):
                sentry.layout("x86_64", raw[:end])

    def check_arch(self, name, unpacker):
        arch = TARGET[name][0]
        work = Path(self.enterContext(TemporaryDirectory()))
        elf = program(work, arch)
        raw = elf.read_bytes()
        root = fixture(work, unpacker, name, raw, tier=1, user="guest:team",
                       extra=(("etc/locked", b"private", 0o600),))
        payload = b"\0\n"+bytes(range(96))
        expected = Result(37, b"hello World"+payload, b"done\n")
        if shutil.which("qemu-"+arch):
            actual = subprocess.run(["qemu-"+arch, elf, "World"], input=payload, capture_output=True,
                                    timeout=10)
            self.assertEqual(Result(actual.returncode, actual.stdout, actual.stderr), expected)
        with Store(work/"store") as store:
            img = Image(store, root.hex(), tiers=1)
            with self.assertRaises(ValueError):
                Image(store, root.hex(), tiers=2)
            with self.assertRaises(ValueError):
                sentry.prepare(img, [], "/bin/sh", b"")
            for bad in (["/etc/locked"], ["/bin/sh"], ["../etc/passwd"], ["/etc"],
                        ["/etc/passwd", "/etc/passwd"]):
                with self.assertRaises(ValueError):
                    sentry.prepare(img, ["read"], None, b"", files=bad)
            sentry.compile_pair(work, arch)
            _, plan, profile = sentry.prepare(img, ["read"], None, b"", files=["/etc/passwd"])
            board = sentry.link(work, arch, plan, profile)
            self.assertEqual(sentry.execute(arch, board, 10, img.fuel), Result(0, b"1234", b""))
            for arg in ("World", "policy", "fault"):
                with self.subTest(arch=arch, arg=arg):
                    _, plan, profile = sentry.prepare(img, [arg], None, payload)
                    board = sentry.link(work, arch, plan, profile)
                    if arg == "fault":
                        with self.assertRaises(ValueError):
                            sentry.execute(arch, board, 10, img.fuel)
                        continue
                    result = sentry.execute(arch, board, 10, img.fuel)
                    self.assertEqual(result, expected if arg == "World" else Result(0, b"", b""))
                    if arg == "World" and arch == "aarch64":
                        _, plan, profile = sentry.prepare(img, [arg], None, payload, arm16=True)
                        board = sentry.link(work, arch, plan, profile, arm16=True)
                        self.assertEqual(sentry.execute(arch, board, 10, img.fuel), expected)

    def test_boards(self):
        with Unpacker() as guest:
            for arch in TARGET:
                with self.subTest(arch=arch):
                    self.check_arch(arch, guest)


if __name__ == "__main__":
    unittest.main(verbosity=2)

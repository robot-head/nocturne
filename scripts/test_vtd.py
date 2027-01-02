"""Run the UEFI remapping driver against independent scripted DRHDs."""
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

from boot_abi import check_manifests
from native import compile_object
from rv64 import ROOT, zig
from test_firmware import table
from uefi import EXPORTS, SOURCE


def dmar(mask, owner, *, base=0xfed90000):
    records = bytearray(struct.pack("<BB10x", 38, 1))
    # Deliberately enumerate in the opposite order to the MMIO aperture.
    for slot in reversed(range(4)):
        if mask & (1 << slot):
            records.extend(struct.pack("<HHIQ", 0, 24, 0, base+slot*4096))
            records.extend(bytes((1, 8, 0, 0, 0, 0, 5 if slot == owner else 8+slot, 0)))
    return table(b"DMAR", records)


class Remapping(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        work = Path(folder.name)
        obj = compile_object(ROOT/"nucleus/firmware", work, "boot", EXPORTS, "x86_64-unknown-linux-gnu")
        check_manifests(work, "x86_64", ("boot",))
        cls.program = work/"units"
        subprocess.run([*zig(), "cc", "-target", "x86_64-linux-gnu", "-O2", "-UNDEBUG",
                        "-Wall", "-Wextra", "-Werror", "-ffunction-sections", "-Wl,--gc-sections",
                        ROOT/"tests/firmware/vtd.c", SOURCE/"handoff.c", obj, "-o", cls.program],
                       check=True)

    def exercise(self, mask, owner, fault="ok", reason=None, data=None, count=None):
        if count is None:
            count = mask.bit_count()
        if data is None:
            data = dmar(mask, owner)
        result = subprocess.run([self.program, str(mask), str(owner), fault, str(count)],
                                input=data, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 65 if reason else 0, (result.stdout, result.stderr))
        if reason:
            self.assertTrue(result.stdout.endswith(b"VT-d  stopped at "+reason.encode()), result.stdout)
        else:
            self.assertIn(b"MSI-X  admin=224  io=225  APIC=0", result.stdout)

    def test_all_routes(self):
        for mask in range(1, 16):
            for owner in range(4):
                if mask & (1 << owner):
                    with self.subTest(mask=mask, owner=owner):
                        self.exercise(mask, owner)

    def test_aperture_and_count(self):
        self.exercise(3, 0, "routing", "routing", dmar(3, 0, base=0xfed8f000))
        self.exercise(3, 0, "routing", "routing", dmar(3, 0, base=0xfed93000))
        self.exercise(3, 0, "routing", "routing", count=1)
        self.exercise(3, 0, "routing", "routing", count=3)

    def test_qemu8_width_readback(self):
        for owner in (0, 3):
            self.exercise(13, owner, "qemu8")

    def test_stop(self):
        for injection in ("features", "handoff", "command", "completion", "late-fault",
                          "inactive", "pending", "head", "master", "lost", "fault", "grant",
                          "root", "irta", "queue", "size", "width"):
            reason = {"inactive": "master", "lost": "routing", "late-fault": "fault"}.get(
                injection, injection)
            if injection in ("size", "width"):
                reason = "queue"
            for owner in (0, 3):
                with self.subTest(owner=owner, fault=injection):
                    self.exercise(13, owner, injection, reason)


if __name__ == "__main__":
    unittest.main(verbosity=2)

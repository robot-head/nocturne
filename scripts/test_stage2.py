"""Exercise real guest accesses on the stage-2 board without a Linux download."""
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from aegis_vm import START, END, capture
from guest_boot import ARM, MIB, RETIRED, RV, command, compile_board, layout
from rv64 import ROOT, zig

FAULT = b"\nNocturne stage2 guest fault\n"


def stub(work, arch):
    obj = work / "probe.o"
    out = work / "probe.bin"
    if arch == "rv64":
        cpu, emulation, name, addr = "riscv64", "elf64lriscv", "rv64.S", RV+2*MIB
    else:
        cpu, emulation, name, addr = "aarch64", "aarch64elf", "arm.S", ARM
    subprocess.run([*zig(), "cc", "-target", cpu+"-linux-gnu", "-ffreestanding", "-nostdlib",
                    "-g0", "-c", ROOT / "tests/stage2" / name, "-o", obj], check=True)
    subprocess.run([*zig(), "ld.lld", "-m", emulation, "--oformat", "binary", "--no-relax",
                    f"-Ttext={addr:#x}", obj, "-o", out], check=True)
    return bytearray(out.read_bytes())


class Monitor(unittest.TestCase):
    def test_placement(self):
        image = bytearray(64)
        image[56:60] = b"ARM\x64"
        struct.pack_into("<3Q", image, 8, 0x80000, 32*MIB, 10)
        p = layout("aarch64", 256, image, MIB)
        self.assertEqual(p.entry, ARM+0x80000)
        self.assertEqual(p.initrd, ARM+252*MIB)
        self.assertEqual(p.dtb, ARM+254*MIB)
        for spec in (("x86_64", 256, image, 1), ("rv64", 256, image, 1),
                     ("aarch64", 64, image, 32*MIB),
                     ("aarch64", 48, image, 1), ("aarch64", 80, image, 1),
                     ("aarch64", 768, image, 1), ("aarch64", 256, image, 0),
                     ("aarch64", 256, image[:63], 1), ("aarch64", 256, bytes(64), 1)):
            with self.assertRaises(ValueError):
                layout(*spec)
        for offset, length, flags in ((0, 0, 0), (1, 1, 0), (0, 1, 1), (2*MIB, 1, 0),
                                      (0, 255*MIB, 0)):
            struct.pack_into("<3Q", image, 8, offset, length, flags)
            with self.assertRaises(ValueError):
                layout("aarch64", 256, image, 1)

    def test_retirement(self):
        frame = START + bytes(12) + END
        for suffix in (b"", FAULT, RETIRED + FAULT):
            with self.assertRaisesRegex(ValueError, "did not retire"):
                capture([sys.executable, "-c", f"import os; os.write(1,{frame+suffix!r})"],
                        10, stage2=True)

    def check_access(self, arch, base, banner, unsupported):
        work = Path(self.enterContext(TemporaryDirectory(prefix="stage2,"+arch+"-")))
        board = compile_board(work, arch)
        probe = stub(work, arch)
        kernel = work / "kernel"
        (work / "initrd").write_bytes(b"test")
        kernel.write_bytes(probe)
        size = 64
        cmd = command(arch, size, probe, work, board=board)
        self.assertEqual(cmd[cmd.index("-nic")+1], "none")
        self.assertFalse({"-drive", "-virtfs", "-fsdev", "-netdev", "-semihosting"} & set(cmd))
        end = base+size*MIB
        for address, expected in ((base, b"PK"+RETIRED), (end-1, b"PK"+RETIRED),
                                  (base-1, b"P"+FAULT), (end, b"P"+FAULT),
                                  (0x0a000000, b"P"+FAULT)):
            with self.subTest(address=hex(address)):
                struct.pack_into("<Q", probe, 64, address)
                kernel.write_bytes(probe)
                trace = subprocess.check_output(cmd, timeout=20)
                self.assertEqual(trace, banner+expected)
        cmd[cmd.index("-cpu")+1] = unsupported
        self.assertEqual(subprocess.check_output(cmd, timeout=20), b"\nNocturne stage2 unsupported\n")

    def test_arm(self):
        self.check_access("aarch64", ARM, b"Nocturne EL2 VHE 16K\n", "cortex-a72")

    def test_rv(self):
        self.check_access("rv64", RV, b"Nocturne HS Sv48x4\n", "rv64,h=off")


if __name__ == "__main__":
    unittest.main()

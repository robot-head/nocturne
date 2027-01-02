"""Exercise real guest accesses on the stage-2 board without a Linux download."""
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from aegis_vm import START, END, capture
from guest_boot import ARM, MIB, RETIRED, command, compile_board, layout
from rv64 import ROOT, zig

FAULT = b"\nNocturne stage2 guest fault\n"


def stub(work):
    obj = work / "probe.o"
    out = work / "probe.bin"
    subprocess.run([*zig(), "cc", "-target", "aarch64-linux-gnu", "-ffreestanding", "-nostdlib",
                    "-g0", "-c", ROOT / "tests/stage2/arm.S", "-o", obj], check=True)
    subprocess.run([*zig(), "ld.lld", "-m", "aarch64elf", "--oformat", "binary",
                    "-Ttext=0x42000000", obj, "-o", out], check=True)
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
        for spec in (("x86_64", 256, image, 1), ("aarch64", 64, image, 32*MIB),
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

    def test_arm(self):
        work = Path(self.enterContext(TemporaryDirectory(prefix="stage2,arm-")))
        board = compile_board(work, "aarch64")
        probe = stub(work)
        kernel = work / "kernel"
        (work / "initrd").write_bytes(b"test")
        kernel.write_bytes(probe)
        size = 64
        cmd = command("aarch64", size, probe, work, board=board)
        self.assertEqual(cmd[cmd.index("-nic")+1], "none")
        self.assertFalse({"-drive", "-virtfs", "-fsdev", "-netdev", "-semihosting"} & set(cmd))
        end = ARM+size*MIB
        for address, expected in ((ARM, b"PK"+RETIRED), (end-1, b"PK"+RETIRED),
                                  (ARM-1, b"P"+FAULT), (end, b"P"+FAULT),
                                  (0x0a000000, b"P"+FAULT)):
            with self.subTest(address=hex(address)):
                struct.pack_into("<Q", probe, 64, address)
                kernel.write_bytes(probe)
                trace = subprocess.check_output(cmd, timeout=20)
                self.assertEqual(trace, b"Nocturne EL2 VHE 16K\n"+expected)
        cmd[cmd.index("-cpu")+1] = "cortex-a72"
        self.assertEqual(subprocess.check_output(cmd, timeout=20), b"\nNocturne stage2 unsupported\n")


if __name__ == "__main__":
    unittest.main()

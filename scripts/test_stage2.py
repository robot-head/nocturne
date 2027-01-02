"""Exercise real guest accesses on the stage-2 board without a Linux download."""
import os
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

    def test_bzimage(self):
        import guest_vmx
        raw = bytearray(8192)
        raw[0x1fe:0x200] = b"\x55\xaa"
        raw[0x201] = 0x6a
        raw[0x202:0x206] = b"HdrS"
        struct.pack_into("<H", raw, 0x206, 0x20c)
        raw[0x211] = raw[0x236] = 1
        struct.pack_into("<II", raw, 0x22c, 0x7fffffff, 2*MIB)
        struct.pack_into("<I", raw, 0x238, 2048)
        struct.pack_into("<QI", raw, 0x258, 16*MIB, 32*MIB)
        image = guest_vmx.linux(64, raw, MIB)
        self.assertEqual(image.code, raw[2560:])
        self.assertEqual(image.initrd, 63*MIB)
        self.assertEqual(struct.unpack_from("<III", image.params, 0x214), (16*MIB, 63*MIB, MIB))
        self.assertEqual(image.params[4096:], guest_vmx.CMD)
        for pos in (0x1fe, 0x201, 0x202, 0x206, 0x211, 0x232, 0x236, 0x239, 0x263):
            damaged = raw.copy()
            damaged[pos] = 0
            with self.subTest(pos=hex(pos)), self.assertRaises(ValueError):
                guest_vmx.linux(64, damaged, 1024)
        for budget, size in ((32, 1), (66, 1), (64, 17*MIB), (256, 0)):
            with self.assertRaises(ValueError):
                guest_vmx.linux(budget, raw, size)

    @unittest.skipUnless(os.environ.get("BOCHS"), "set BOCHS to a Bochs 3 binary with the term plugin")
    def test_vmx(self):
        import guest_vmx
        work = Path(self.enterContext(TemporaryDirectory()))
        board = compile_board(work, "x86_64")
        obj, out = work / "probe.o", work / "probe.bin"
        subprocess.run([*zig(), "cc", "-target", "x86_64-linux-gnu", "-ffreestanding", "-nostdlib",
                        "-g0", "-c", ROOT / "tests/stage2/pc.S", "-o", obj], check=True)
        subprocess.run([*zig(), "ld.lld", "-m", "elf_x86_64", "--oformat", "binary",
                        "-Ttext=0x1000000", obj, "-o", out], check=True)
        code = bytearray(out.read_bytes())
        end = 64*MIB
        banner = b"Nocturne VMX EPT VPID\n"
        for address, expected in ((0, b"PK"+RETIRED), (end-1, b"PK"+RETIRED), (end, b"P"+FAULT)):
            with self.subTest(address=hex(address)):
                folder = work / str(address)
                folder.mkdir()
                struct.pack_into("<Q", code, 64, address)
                image = guest_vmx.Image(bytes(4096), code, 60*MIB)
                guest_vmx.build(folder, board, 64, image, b"test")
                self.assertEqual(guest_vmx.emulate(folder, 20), banner+expected)
        guest_vmx.build(work, board, 64, image, b"test", cpu="athlon64_clawhammer")
        self.assertEqual(guest_vmx.emulate(work, 20), b"\nNocturne stage2 unsupported\n")


if __name__ == "__main__":
    unittest.main()

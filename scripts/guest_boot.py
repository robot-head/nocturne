"""Build the Vesper stage-2 monitor and place a private Linux guest behind it."""
from dataclasses import dataclass
import json
import os
import struct
import subprocess

from astral_manifest import check
import guest_fdt
from rv64 import ROOT, VESPER, zig

HV = ROOT / "nucleus/hv"
MIB = 1 << 20
RETIRED = b"\nNocturne stage2 retired\n"
ARM = 0x42000000
RV = 0x82000000


@dataclass(frozen=True)
class Layout:
    memory: int
    entry: int
    initrd: int
    dtb: int


def layout(arch, memory, boot, size):
    check(arch in ("aarch64", "rv64"), "QEMU stage 2 requires AArch64 or RV64")
    check(64 <= memory <= 512 and memory % 32 == 0,
          "stage 2 needs 64 to 512 MiB in whole 32 MiB extents")
    check(len(boot) >= 64, "truncated Linux Image")
    offset, length, flags = struct.unpack_from("<3Q", boot, 8)
    check(not flags & 1 and length > 0, "unsupported Linux load fields")
    if arch == "rv64":
        check(boot[56:60] == b"RSC\x05" and offset == 2*MIB, "expected a supervisor RV64 Image")
        base = RV
    else:
        check(boot[56:60] == b"ARM\x64" and offset < 2*MIB and offset % 4096 == 0,
              "expected an uncompressed Arm64 Image")
        base = ARM
    entry = base + offset
    dtb = base + (memory-2)*MIB
    initrd = (dtb-size) & -(2*MIB)
    check(0 < size <= memory*MIB//2 and entry + max(length, len(boot)) <= initrd,
          "kernel, initrd and device tree must fit disjoint guest memory")
    return Layout(memory, entry, initrd, dtb)


def compile_board(work, arch):
    interface = work / "hv.json"
    obj = work / "hv.o"
    target = "riscv64gc" if arch == "rv64" else arch
    subprocess.run([VESPER, "build", HV / "virt", "--lib", "--lib-name", "hv",
                    "--interface", interface, "--target", target+"-unknown-linux-gnu",
                    "--simple", "-o", obj], stdout=subprocess.DEVNULL, check=True)
    abi = json.loads(interface.read_bytes())
    scalar = {"kind": "scalar", "name": "u64"}
    check(abi["abi"] == "vesper.native.export-abi/2", "unsupported guest monitor ABI")
    exports = {"vesper_hv_boot": (2, ["GuestBoard"]),
               "vesper_hv_vm_cpuid": (3, []), "vesper_hv_vm_action": (3, [])}
    for fn in abi["functions"]:
        check(exports.pop(fn["symbol"], None) == (len(fn["params"]), fn.get("foreign", []))
              and not fn["result_pointer"] and fn["result"] == scalar
              and all(p["ty"] == scalar and not p["pointer"] for p in fn["params"]),
              "wrong stage-2 entry convention")
    check(not exports, "missing guest monitor exports")
    return obj


def link(work, arch, plan, board):
    obj = work / "boot.o"
    if arch == "rv64":
        target, base, fmt = "riscv64", 0x80000000, ["-m", "elf64lriscv"]
        kernel = work / "nocturne.elf"
    else:
        target, base, fmt = "aarch64", 0x40080000, ["-m", "aarch64elf", "--oformat", "binary"]
        kernel = work / "nocturne.bin"
    subprocess.run([*zig(), "cc", "-target", target+"-linux-gnu", "-ffreestanding", "-nostdlib",
                    "-g0", f"-DGUEST_MIB={plan.memory}", f"-DGUEST_ENTRY={plan.entry:#x}",
                    "-c", HV / arch / "boot.S", "-o", obj], check=True)
    subprocess.run([*zig(), "ld.lld", *fmt, "-static", "--gc-sections",
                    "--no-relax", f"--defsym=KERNEL={base:#x}",
                    "-T", HV / "kernel.ld", obj, board, "-o", kernel], check=True)
    return kernel


def loader(path, address):
    name = str(path.resolve()).replace(",", ",,")
    return ["-device", f"loader,file={name},addr={address:#x},force-raw=on"]


def command(arch, memory, boot, work, *, board=None, wayland=False):
    disk = work / "initrd"
    size = disk.stat().st_size
    plan = layout(arch, memory, boot, size)
    fdt = work / "guest.dtb"
    if arch == "rv64":
        tree, base, tty = guest_fdt.rv, RV, "ttyS0"
        qemu = os.environ.get("QEMU_RV64", "qemu-system-riscv64")
        machine = ["-bios", "none", "-machine", "virt", "-cpu", "rv64,h=on,sstc=on"]
        if wayland:
            # No PLIC is mapped. Linux polls the UART from a timer. Advance
            # virtual time while the hart waits instead of sleeping on the
            # host between small FIFO writes. Keep the host deadline.
            machine.extend(["-icount", "shift=3,sleep=off"])
    else:
        tree, base, tty = guest_fdt.arm, ARM, "ttyAMA0"
        qemu = os.environ.get("QEMU_AARCH64", "qemu-system-aarch64")
        machine = ["-machine", "virt,virtualization=on,gic-version=3,secure=off",
                   "-cpu", "max,sve=off,sme=off"]
    fdt.write_bytes(tree(base, memory*MIB, plan.initrd, size,
                         f"console={tty} quiet loglevel=0 panic=-1 rdinit=/init"))
    monitor = link(work, arch, plan, board or compile_board(work, arch))
    return [qemu, "-nodefaults", "-no-user-config", *machine, "-accel", "tcg", "-m", str(memory+32),
            "-smp", "1", "-nic", "none", "-display", "none", "-monitor", "none",
            "-serial", "stdio", "-no-reboot", "-kernel", monitor,
            *loader(work / "kernel", plan.entry), *loader(disk, plan.initrd), *loader(fdt, plan.dtb)]

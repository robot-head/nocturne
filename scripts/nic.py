"""Build the explicitly enabled VirtIO network adapter."""
import subprocess

from boot_abi import check_manifests
from capsule import TARGETS
from native import compile_object
from rv64 import ROOT, zig

SOURCE = ROOT/"drivers/nic"
EXPORTS = {
    "bind": ("words",),
    "prepare": ("buffer", "buffer", "bytes", "u64", "u64", "u64"),
    "collect": ("bytes", "bytes", "buffer", "u64", "u64"),
    "phase": ("u64", "u64", "u64"),
    "pci": ("u64", "u64"),
}


def compile_nic(work, arch, *, quiet=False):
    return compile_object(SOURCE, work, "nic", EXPORTS, TARGETS[arch][1]+"-unknown-linux-gnu", quiet=quiet)


def adapter(work, arch):
    options = ["-mcmodel=medany"] if arch == "riscv64" else ["-mgeneral-regs-only"]
    obj = work/"interface.o"
    subprocess.run([*zig(), "cc", "-target", arch+"-linux-gnu", "-ffreestanding",
                    "-nostdlib", "-fno-stack-protector", "-fno-pic", "-fno-builtin",
                    "-Wall", "-Wextra", "-Werror", "-Oz", "-g0", *options,
                    "-c", SOURCE/"adapter.c", "-o", obj], check=True)
    return obj


def driver(work, arch):
    machine = compile_nic(work, arch, quiet=True)
    check_manifests(work, arch, ("nic",))
    return [machine, adapter(work, arch)]

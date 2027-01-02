"""VirtIO input for an explicit guest console keyboard."""
import subprocess

from boot_abi import check_manifests
from capsule import TARGETS
from native import compile_object
from rv64 import ROOT, zig

SOURCE = ROOT/"drivers/keyboard"
EXPORTS = {
    "bind": ("words",),
    "phase": ("u64", "u64", "u64"),
    "pci": ("u64", "u64"),
    "prepare": ("buffer", "u64"),
    "completion": ("u64", "u64", "u64", "u64"),
    "stroke": ("u64", "u64"),
}


def compile_keyboard(work, arch, *, quiet=False):
    return compile_object(SOURCE, work, "keyboard", EXPORTS,
                          TARGETS[arch][1]+"-unknown-linux-gnu", quiet=quiet)


def adapter(work, arch, *, network=False):
    obj = work/"input.o"
    options = ["-mcmodel=medany"] if arch == "riscv64" else ["-mgeneral-regs-only"]
    if network:
        options.extend(["-DSTREAM_NO_FAULT_HOOKS", "-DNOCTURNE_NIC"])
    subprocess.run([*zig(), "cc", "-target", arch+"-linux-gnu", "-ffreestanding",
                    "-nostdlib", "-fno-stack-protector", "-fno-pic", "-fno-builtin",
                    "-Wall", "-Wextra", "-Werror", "-Oz", "-g0", *options,
                    "-c", SOURCE/"adapter.c", "-o", obj], check=True)
    return obj


def driver(work, arch, *, network=False):
    machine = compile_keyboard(work, arch, quiet=True)
    check_manifests(work, arch, ("keyboard",))
    return [machine, adapter(work, arch, network=network)]


def device(arch, *, mmio_configured=False):
    if arch == "x86_64":
        return ["-device", "virtio-keyboard-pci,addr=07.0,disable-legacy=on"]
    if arch not in ("riscv64", "aarch64"):
        raise ValueError("unknown keyboard bus")
    args = [] if mmio_configured else ["-global", "virtio-mmio.force-legacy=false"]
    return [*args, "-device", "virtio-keyboard-device,bus=virtio-mmio-bus.2"]

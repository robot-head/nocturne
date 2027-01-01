"""QEMU's opt-in, single-surface fw_cfg display for the initial task."""
import subprocess


def driver(work, arch):
    from rv64 import ROOT, zig
    options = ["-mcmodel=medany"] if arch == "riscv64" else ["-mgeneral-regs-only"]
    obj = work/"ramfb.o"
    subprocess.run([*zig(), "cc", "-target", arch+"-linux-gnu", "-ffreestanding",
                    "-nostdlib", "-fno-stack-protector", "-fno-pic", "-fno-builtin",
                    "-Wall", "-Wextra", "-Werror", "-Oz", "-g0", *options,
                    "-c", ROOT/"nucleus/display/ramfb.c", "-o", obj], check=True)
    from boot_abi import check_manifests
    from native import compile_object
    from capsule import TARGETS
    abi = TARGETS[arch][1]+"-unknown-linux-gnu"
    checker = compile_object(ROOT/"nucleus/display", work, "screen",
                             {"selector": ["bytes"], "prepare": ["buffer"] + ["u64"] * 4}, abi, quiet=True)
    check_manifests(work, arch, ("screen",))
    return [obj, checker]


def attach(command):
    return [*command, "-vga", "none", "-device", "ramfb"]

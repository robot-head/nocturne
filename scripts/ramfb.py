"""QEMU fw_cfg scanout. Only the interactive profile gets inspection."""
import json
import subprocess

EXPORTS = {"selector": ["bytes"], "prepare": ["buffer"] + ["u64"] * 4,
           "private_surface": ["buffer"] + ["u64"] * 5,
           "inspect": ["word_buffer", "words", "bytes"] + ["u64"] * 3}


def driver(work, arch, *, keyboard=False):
    from rv64 import ROOT, zig
    options = ["-mcmodel=medany"] if arch == "riscv64" else ["-mgeneral-regs-only"]
    if arch == "aarch64":
        # enable_output runs before SCTLR_EL1.M. Even ordinary RAM
        # requires natural alignment under Device memory semantics.
        options += ["-mstrict-align", "-fno-slp-vectorize"]
    if keyboard:
        atlas = ROOT/"vesperglass/terminal/data/atlas.bin"
        options += ["-DNOCTURNE_KEYBOARD", "-DNOCTURNE_ATLAS="+json.dumps(str(atlas))]
    obj = work/"ramfb.o"
    subprocess.run([*zig(), "cc", "-target", arch+"-linux-gnu", "-ffreestanding",
                    "-nostdlib", "-fno-stack-protector", "-fno-pic", "-fno-builtin",
                    "-Wall", "-Wextra", "-Werror", "-Oz", "-g0", *options,
                    "-c", ROOT/"nucleus/display/ramfb.c", "-o", obj], check=True)
    from boot_abi import check_manifests
    from native import compile_object
    from capsule import TARGETS
    abi = TARGETS[arch][1]+"-unknown-linux-gnu"
    checker = compile_object(ROOT/"nucleus/display", work, "screen", EXPORTS, abi, quiet=True)
    check_manifests(work, arch, ("screen",))
    return [obj, checker]


def attach(command):
    return [*command, "-vga", "none", "-device", "ramfb"]

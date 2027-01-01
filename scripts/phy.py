#!/usr/bin/env python3
"""Build and boot the unprivileged vendor PHY fixture through the Astral loader."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

import ports
import rv64
from native import Library, compile_object
from rv64 import ROOT, SPLASH, require, zig

PHY = ROOT / "drivers/phy"
TARGETS = {
    "riscv64": (1, "riscv64gc", "elf64lriscv"),
    "aarch64": (2, "aarch64", "aarch64elf"),
    "x86_64": (3, "x86_64", "elf_x86_64"),
}
MESSAGE = (b"PHY  1000 Mbps, rejected 7 invalid reports and calls\n"
           b"Nucleus  donation retired\n")


def capsule(work, arch, envelope, loader, negative):
    isa, _, machine = TARGETS[arch]
    opts = [] if arch == "riscv64" else ["-mgeneral-regs-only"]
    if negative:
        opts.append("-DBAD_DRIVER")
    objects = []
    for source in ("vendor.c", "task.c", "arch/user.S"):
        obj = work / (Path(source).name + ".o")
        subprocess.run([*zig(), "cc", "-target", f"{arch}-linux-gnu", *opts,
                        "-ffreestanding", "-nostdlib", "-fno-stack-protector", "-fno-pic",
                        "-fno-builtin", "-ffunction-sections", "-Oz", "-g0", "-c",
                        PHY / source, "-o", obj], check=True)
        objects.append(obj)
    elf = work / "driver.elf"
    subprocess.run([*zig(), "ld.lld", "-m", machine, "-static", "--gc-sections",
                    "--no-relax", "-z", "max-page-size=4096", "-T", PHY / "arch/user.ld",
                    *objects, envelope, "-o", elf], check=True)
    raw = elf.read_bytes()
    text = loader.call("capsule", isa, raw)
    require(0 < text <= 65536, f"{arch} capsule denied by Astral")
    require(loader.call("capsule", isa, raw[:100]) == 0 and
            loader.call("capsule", isa, raw[:68] + b"\x07" + raw[69:]) == 0,
            "truncated or writable code admitted")
    # Copy the exact buffer checked above, never reopen a package by path.
    payload = bytearray(0x12000)
    for i in range(3):
        _, _, offset, va, _, size, _, _ = struct.unpack_from("<IIQQQQQQ", raw, 64 + 56 * i)
        start = va - 0x400000
        payload[start:start + size] = raw[offset:offset + size]
    require(len(payload) == 0x12000, "bad load range")
    flat = work / "driver.bin"
    flat.write_bytes(payload)
    init = work / "payload.S"
    init.write_text('.section .user,"ax"\n.globl init\ninit:\n.incbin ' +
                    json.dumps(str(flat)) + '\n.globl image_end\nimage_end:\n')
    return init, text


def boot(work, image, arch, negative, size):
    trace = work / "driver.trace"
    args = ["-m", "128M", "-nic", "none", "-monitor", "none", "-serial", "stdio",
            "-kernel", image, "-d", "int,guest_errors", "-D", trace]
    expected = 0
    if arch == "riscv64":
        cmd = [rv64.QEMU, "-machine", "virt", "-cpu", "rv64", "-bios", "none", "-nographic"]
        greeting = b"Nocturne  RV64 Sv48  harts=1\n"
        expected = 14 if negative else 0
    elif arch == "aarch64":
        cmd = [os.getenv("QEMU_AARCH64", "qemu-system-aarch64"), "-machine",
               "virt,gic-version=3", "-cpu", "max", "-nographic"]
        greeting = b"Nocturne  AArch64 EL1  GICv3\n"
    else:
        cmd = [os.getenv("QEMU_X86_64", "qemu-system-x86_64"), "-machine", "pc", "-cpu",
               "max", "-display", "none", "-no-reboot", "-device",
               "isa-debug-exit,iobase=0xf4,iosize=0x04"]
        greeting = b"Nocturne  x86-64  IDT  PML4\nIsolation  PKRU\n"
        expected = 65 if negative else 33
    result = subprocess.run(cmd + args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=30)
    if arch == "aarch64" and b"Isolation  POR_EL0\n" in result.stdout:
        greeting += b"Isolation  POR_EL0\n"
    output = SPLASH.read_bytes() + greeting + (b"!" if negative else MESSAGE)
    require((result.returncode, result.stdout) == (expected, output),
            f"{arch} unexpected driver exit {result.returncode}, tail {result.stdout[-100:]!r}")
    events = trace.read_text()
    if arch == "riscv64":
        faults = re.findall(r"async:0, cause:0+5, epc:0x(\w+), tval:0x(\w+)", events)
        require("desc=user_ecall" in events and "desc=supervisor_ecall" in events,
                "missing PMP or user service")
    elif arch == "aarch64":
        faults = [(pc, far) for far, pc in re.findall(
            r"with FAR 0x(\w+)\n.*?with ELR 0x(\w+)", events, re.S)]
        require("...from EL0 to EL1" in events and "handled as PSCI" in events,
                "missing EL0 entry or shutdown")
    else:
        faults = re.findall(r"v=0e e=0025 i=0 cpl=3 .*?pc=(\w+) .*?CR2=(\w+)", events)
        require("v=80 e=0000 i=1 cpl=3" in events, "missing CPL3 calls")
    if negative:
        require(len(faults) == 1 and int(faults[0][1], 16) == 0x421000 and
                0x400000 <= int(faults[0][0], 16) < 0x400000 + size,
                f"missing foreign access denial {faults!r}")
    else:
        require(not faults, "unexpected data abort")
    detail = "foreign domain read denied" if negative else "poll, validation and reopen passed"
    print(f"{arch} PHY ({size} bytes of code) {detail}")


def build(work, arch, loader, output):
    work.mkdir()
    envelope = compile_object(PHY, work, "phy", {"poll": ["u32"]},
                              TARGETS[arch][1] + "-unknown-linux-gnu", ["VendorPhy"])
    if arch == "riscv64":
        rv64.compile_nucleus(work)
    else:
        board = ports.compile_board(work, arch)
    for negative in ([False] if output else [False, True]):
        case = work / ("denied" if negative else "admitted")
        case.mkdir()
        init, size = capsule(case, arch, envelope, loader, negative)
        image = case / "board.elf"
        if arch == "riscv64":
            shutil.copyfile(work / "rv64.o", case / "rv64.o")
            rv64.link(case, 1, init, image, text=size)
        else:
            image = ports.link(case, arch, image, board, False, init, size)
        if output:
            output.mkdir(parents=True, exist_ok=True)
            for f in {case / "driver.elf", case / "board.elf", image}:
                shutil.copyfile(f, output / f.name)
            print(f"Boot {output / image.name}")
        else:
            boot(case, image, arch, negative, size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("test", "build"))
    parser.add_argument("arch", choices=TARGETS, nargs="?")
    parser.add_argument("-o", type=Path, default=ROOT / "build/phy")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        loader = Library(ROOT / "astral/loader", work, "check", {"capsule": ["u64", "bytes"]})
        for arch in ([args.arch] if args.arch else TARGETS):
            build(work / arch, arch, loader, args.o / arch if args.mode == "build" else None)


if __name__ == "__main__":
    main()

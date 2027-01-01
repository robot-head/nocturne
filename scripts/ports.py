#!/usr/bin/env python3
"""Build and exercise Nocturne's single-core EL1 board."""
import argparse
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from rv64 import ROOT, SPLASH, VESPER, require, zig

PORTS = ROOT / "nucleus/ports"
LAYOUTS = {
    # ELF machine number, kernel address, physically distinct init page
    "aarch64": (183, 0x40080000, 0x40200000),
}
PAGE = 4096


def compile_board(work, arch):
    interface = work / "board.json"
    obj = work / "board.o"
    subprocess.run([VESPER, "build", PORTS, "--lib", "--lib-name", "hal",
                    "--interface", interface, "--target", f"{arch}-unknown-linux-gnu",
                    "--simple", "-o", obj], check=True)
    abi = json.loads(interface.read_bytes())
    expected = {"vesper_hal_boot_entry": 1, "vesper_hal_prepare": 6}
    scalar = {"kind": "scalar", "name": "u64"}
    require(abi["abi"] == "vesper.native.export-abi/2", "unsupported export interface")
    for f in abi["functions"]:
        require(expected.pop(f["symbol"], None) == len(f["params"]) and
                f["result"] == scalar and not f["result_pointer"] and
                all(p["ty"] == scalar and not p["pointer"] for p in f["params"]),
                "wrong calling convention for " + f["symbol"])
    require(not expected, "missing board entry point")
    return obj


def audit(image, arch):
    machine, base, user = LAYOUTS[arch]
    data = image.read_bytes()
    magic, kind, isa, version, pc, phoff, _, _, _, size, count = struct.unpack_from(
        "<16sHHIQQQIHHH", data)
    require(magic[:7] == b"\x7fELF\x02\x01\x01" and (isa, kind, version, pc) ==
            (machine, 2, 1, base), "unexpected kernel ABI or entry")
    require(size == 56 and count == 4, "unexpected ELF load plan")
    previous = base
    for i, expected in enumerate((5, 4, 6, 5)):
        typ, mode, offset, va, pa, file_size, mem_size, align = struct.unpack_from(
            "<IIQQQQQQ", data, phoff + i * size)
        require(typ == 1 and mode == expected and va == pa and pa % PAGE == 0
                and align == PAGE and offset % PAGE == 0 and mem_size > 0
                and file_size <= mem_size and offset + file_size <= len(data)
                and previous <= pa, f"bad load segment {i}")
        if i != 2:
            require(file_size == mem_size, "implicit data in a read-only segment")
        if i == 0:
            require(pa == base, "entry must start in text")
        if i == 3:
            require(pa == user and mem_size <= PAGE, "init must occupy its own page")
        previous = pa + mem_size


def link(work, arch, image, board, negative):
    _, base, user = LAYOUTS[arch]
    objects = []
    for name in ("start", "init"):
        obj = work / (name + ".o")
        args = ["-DNO_HANDLER"] if negative else []
        subprocess.run([*zig(), "cc", "-target", f"{arch}-linux-gnu",
                        "-ffreestanding", "-nostdlib", "-g0",
                        f"-DNOCTURNE_SPLASH={json.dumps(str(SPLASH))}", *args, "-c",
                        PORTS / arch / (name + ".S"), "-o", obj], check=True)
        objects.append(obj)
    subprocess.run([*zig(), "ld.lld", "-m", "aarch64elf", "-static", "--gc-sections",
                    "--no-relax", "-z", "max-page-size=4096", f"--defsym=KERNEL={base}",
                    f"--defsym=USER_IMAGE={user}", "-T", PORTS / "kernel.ld",
                    *objects, board, "-o", image], check=True)
    audit(image, arch)


def boot_arm(image, cpu, negative):
    trace = image.with_suffix(".trace")
    qemu = os.environ.get("QEMU_AARCH64", "qemu-system-aarch64")
    result = subprocess.run([qemu, "-machine", "virt,gic-version=3", "-cpu", cpu,
                             "-m", "128M", "-nic", "none", "-monitor", "none", "-nographic",
                             "-serial", "stdio", "-kernel", image, "-d", "int,guest_errors",
                             "-D", trace], timeout=20, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, check=True)
    prefix = SPLASH.read_bytes() + b"Nocturne  AArch64 EL1  GICv3\n"
    expected = (b"!" if negative else
                b"Init  EL0 capability, unmap, RX and timer checks passed\n"
                b"Nucleus  donation retired\n")
    require(result.stdout == prefix + expected, f"{cpu} console mismatch: {result.stdout[-150:]!r}")
    events = trace.read_text()
    require(all(x.startswith(("Taking exception ", "...", "Exception return "))
                for x in events.splitlines()), "unexpected board or guest error")
    traps = re.findall(r"Taking exception \d+ \[([^]]+)\]", events)
    require(set(traps) <= {"SVC", "IRQ", "Data Abort", "Hypervisor Call"}
            and traps.count("Hypervisor Call") == 1 and "handled as PSCI call" in events,
            "unexpected EL1 trap or shutdown")
    require(events.count("...from EL0 to EL1") == len(traps) - 1, "non-user trap")
    faults = [(int(esr, 16), int(far, 16)) for esr, far in re.findall(
        r"with ESR 0x24/0x(\w+)\n\.\.\.with FAR 0x(\w+)", events)]
    wanted = ([(0x9200000f, 0x9000000)] if negative else
              [(0x92000007, 0x420000), (0x9200004f, 0x400000)])
    require(faults == wanted and traps.count("Data Abort") == len(wanted),
            f"unexpected data aborts {faults!r}")
    if not negative:
        require(traps.count("IRQ") > 0 and traps.count("SVC") > 50, "missing IRQ or syscall")
    print(f"AArch64 {cpu} passed, {traps.count('IRQ')} timer IRQs, {len(faults)} expected faults")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["build", "test"])
    parser.add_argument("arch", choices=LAYOUTS)
    parser.add_argument("-o", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        board = compile_board(work, args.arch)
        if args.mode == "build":
            image = args.o or ROOT / f"build/nocturne-{args.arch}.elf"
            image.parent.mkdir(exist_ok=True, parents=True)
            link(work, args.arch, image, board, False)
            print(f"Built {image}")
            return
        for bad in (False, True):
            image = work / ("negative.elf" if bad else "kernel.elf")
            link(work, args.arch, image, board, bad)
            for cpu in ("cortex-a72", "max"):
                boot_arm(image, cpu, bad)


if __name__ == "__main__":
    main()

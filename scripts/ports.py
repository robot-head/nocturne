#!/usr/bin/env python3
"""Build and exercise Nocturne's single-core EL1 and x86-64 boards."""
import argparse
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from capsule_layout import MAX_TEXT, PAGE, STACK_TOP, WINDOW, load_size, valid_peer
from rv64 import ROOT, SPLASH, VESPER, require, zig

PORTS = ROOT / "nucleus/ports"
LAYOUTS = {
    # ELF machine number, kernel address, physically distinct init page
    "aarch64": (183, 0x40080000, 0x40200000),
    "x86_64": (62, 0x100000, 0x300000),
}


def compile_board(work, arch, *, quiet=False):
    interface = work / "board.json"
    obj = work / "board.o"
    subprocess.run([VESPER, "build", PORTS, "--lib", "--lib-name", "hal",
                    "--interface", interface, "--target", f"{arch}-unknown-linux-gnu",
                    "--simple", "-o", obj], check=True,
                   stdout=subprocess.DEVNULL if quiet else None)
    abi = json.loads(interface.read_bytes())
    expected = {"vesper_hal_boot_entry": 1, "vesper_hal_prepare": 6,
                "vesper_hal_prepare_m4": 10, "vesper_hal_tile_entry": 1}
    scalar = {"kind": "scalar", "name": "u64"}
    require(abi["abi"] == "vesper.native.export-abi/2", "unsupported export interface")
    for f in abi["functions"]:
        require(expected.pop(f["symbol"], None) == len(f["params"]) and
                f["result"] == scalar and not f["result_pointer"] and
                all(p["ty"] == scalar and not p["pointer"] for p in f["params"]),
                "wrong calling convention for " + f["symbol"])
    require(not expected, "missing board entry point")
    return obj


def segments_for(image, arch, capsule=False, peer=False):
    machine, base, user = LAYOUTS[arch]
    data = image.read_bytes()
    magic, kind, isa, version, pc, phoff, _, _, _, size, count = struct.unpack_from(
        "<16sHHIQQQIHHH", data)
    require(magic[:7] == b"\x7fELF\x02\x01\x01" and (isa, kind, version, pc) ==
            (machine, 2, 1, base), "unexpected kernel ABI or entry")
    require(size == 56 and count == 4, "unexpected ELF load plan")
    previous = base
    segments = []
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
            require(pa == user and load_size(mem_size, capsule, peer),
                    "invalid user load range")
        segments.append((pa, data[offset:offset + file_size]))
        previous = pa + mem_size
    return segments, previous


def audit(image, arch, capsule=False, peer=False):
    segments, previous = segments_for(image, arch, capsule, peer)
    _, base, _ = LAYOUTS[arch]
    if arch == "x86_64":
        # Multiboot v1 loads a flat image by physical address. Use only
        # the audited load ranges and explicitly zero the gaps.
        raw = bytearray(previous - base)
        for pa, payload in segments:
            raw[pa - base:pa - base + len(payload)] = payload
        header = raw.find(struct.pack("<I", 0x1badb002), 0, 8192)
        require(header >= 0 and header % 4 == 0, "missing Multiboot header")
        fields = struct.unpack_from("<8I", raw, header)
        require(sum(fields[:3]) % (1 << 32) == 0 and fields[1] == 0x10003 and
                fields[3:] == (base + header, base, previous, 0, base),
                "invalid Multiboot address fields")
        flat = image.with_suffix(".bin")
        require(flat != image, "choose an ELF output name distinct from the .bin image")
        flat.write_bytes(raw)
        return flat
    return image


def link(work, arch, image, board, negative, init=None, text=0, peer=0, *, disk=False, display=False,
         network=False, keyboard=False, firmware=False, arm16=False, entry_objects=(), reflect=0,
         apple=None, sprr=False, la57=False, bochs=False):
    require(not bochs or (arch == "x86_64" and not (firmware or display or keyboard or network or disk)),
            "Bochs requires the serial x86-64 board")
    require(not la57 or (arch == "x86_64" and not firmware),
            "LA57 requires the x86-64 Multiboot entry")
    require(not sprr or apple is not None, "SPRR requires an Apple handoff")
    require(not arm16 or (arch == "aarch64" and not (disk or network or display or keyboard or firmware)),
            "16 KiB TTBR0 requires the serial AArch64 board without devices")
    require(disk in (False, "volume-ro", "volume-rw") and (not disk or init is not None),
            "invalid block grant")
    _, base, user = LAYOUTS[arch]
    if apple is not None:
        require(apple in ("t8132", "virt", "virt-el2") and entry_objects and arm16 and
                init and peer and text and not (negative or reflect), "invalid m1n1 console")
    else:
        require(not entry_objects or (arm16 and not init and not negative),
                "the m1n1 handoff check requires the 16 KiB init board")
    objects = list(entry_objects)
    if reflect:
        require(valid_peer(peer, reflect, arm16=arm16)
                and (arch == "x86_64" or reflect % 4 == 0)
                and not (disk or display or network or keyboard or firmware or negative or entry_objects),
                "reflection requires an aligned entry and a serial capsule pair")
    if firmware:
        import uefi
        require(arch == "x86_64" and peer and not (display or network or keyboard or negative),
                "UEFI requires the x86-64 serial capsule pair")
        objects.extend(uefi.handoff(work, storage=bool(disk)))
    if keyboard:
        import guest_keyboard
        require(display and peer > 0 and not negative, "keyboard requires the graphical console")
        objects.extend(guest_keyboard.driver(work, arch, network=network))
    if network:
        import nic
        require(0 < peer and not negative, "invalid network grant")
        objects.extend(nic.driver(work, arch))
    if display:
        from ramfb import driver
        require(0 < peer and not negative, "invalid display grant")
        objects.extend(driver(work, arch, keyboard=keyboard))
    for name in ("start", "disk", "init"):
        obj = work / (name + ".o")
        args = ["-DNO_HANDLER"] if negative else []
        if reflect:
            args.append(f"-DNOCTURNE_REFLECT={reflect}")
        if arm16:
            args.append("-DNOCTURNE_ARM16")
        if la57:
            args.append("-DNOCTURNE_PML5")
        if bochs:
            args.append("-DNOCTURNE_BOCHS")
        if apple is not None and name == "start":
            args.append("-DNOCTURNE_M4")
            if sprr:
                args.append("-DNOCTURNE_SPRR")
            if apple != "t8132":
                args.append("-DNOCTURNE_M4_VIRT")
            if apple == "virt-el2":
                args.append("-DNOCTURNE_TEST_EL2")
        elif entry_objects and name == "start":
            args.append("-D_start=resume_board")
        if firmware and name == "start":
            args.append("-DNOCTURNE_UEFI")
            if disk:
                args.append("-DNOCTURNE_NVME")
        source = PORTS / arch / (name + ".S")
        if display:
            args.append("-DNOCTURNE_DISPLAY")
        if keyboard:
            args.append("-DNOCTURNE_KEYBOARD")
        if network:
            args.append("-DNOCTURNE_NIC")
        if name == "disk" and disk:
            args.append("-DVOLUME_RW" if disk == "volume-rw" else "-DVOLUME_RO")
            if firmware:
                args.append("-DNOCTURNE_NVME")
        if peer:
            require(init is not None and valid_peer(peer, reflect, arm16=arm16), "invalid capsule pair")
            args.append(f"-DWORKER_TEXT={peer:#x}")
        if init is not None:
            require(0 < text <= MAX_TEXT and not negative, "invalid capsule parameters")
            args.append(f"-DCAPSULE_TEXT={text}")
            if name == "init":
                source = init
        subprocess.run([*zig(), "cc", "-target", f"{arch}-linux-gnu",
                        "-ffreestanding", "-nostdlib", "-g0",
                        f"-DNOCTURNE_SPLASH={json.dumps(str(SPLASH))}", *args, "-c",
                        source, "-o", obj], check=True)
        objects.append(obj)
    target = "aarch64elf" if arch == "aarch64" else "elf_x86_64"
    subprocess.run([*zig(), "ld.lld", "-m", target, "-static", "--gc-sections",
                    *(["--defsym=ARM16=1"] if arm16 else []),
                    "--no-relax", "-z", "max-page-size=4096", f"--defsym=KERNEL={base}",
                    f"--defsym=USER_IMAGE={user}", "-T", PORTS / "kernel.ld",
                    *objects, board, "-o", image], check=True)
    return audit(image, arch, bool(text), bool(peer))


def supervisor_events(trace, nested, timer):
    """A successful SME2 guard goes through both an SVC and a real timer."""
    kinds = re.findall(r"Taking exception \d+ \[([^]]+)\] on CPU 0\n\.\.\.from EL1 to EL1", trace)
    expected = ["SVC", timer] if nested else []
    # IRQ and FIQ need not update ESR_EL1. A timer may still show the
    # preceding SVC's syndrome, even when it interrupted a different PC.
    svc = re.findall(r"\[SVC\] on CPU 0\n\.\.\.from EL1 to EL1\n\.\.\.with ESR ([^\n]+)", trace)
    interrupted = re.findall(r"\.\.\.from EL1 to EL1\n(?:\.\.\.[^\n]*\n)*?\.\.\.with ELR (0x\w+)", trace)
    resumed = re.findall(r"Exception return from AArch64 EL1 to AArch64 EL1 PC (0x\w+)", trace)
    require(kinds == expected and trace.count("...from EL1 to EL1") == len(expected)
            and svc == (["0x15/0x5600005a"] if nested else [])
            and len(interrupted) == len(expected) and interrupted == resumed,
            f"unexpected EL1h sequence {kinds!r}: {svc!r}, {interrupted!r} -> {resumed!r}")
    return len(expected)


def run_arm(image, cpu, stage1=None):
    trace = image.with_suffix(".trace")
    qemu = os.environ.get("QEMU_AARCH64", "qemu-system-aarch64")
    boot = (["-kernel", stage1, "-device", f"loader,file={image}"] if stage1
            else ["-kernel", image])
    result = subprocess.run([qemu, "-machine", "virt,gic-version=3", "-cpu", cpu,
                             "-m", "128M", "-nic", "none", "-monitor", "none", "-nographic",
                             "-serial", "stdio", *boot, "-d", "int,guest_errors",
                             "-D", trace], timeout=20, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, check=True)
    return result, trace


def damaged_tiles(image):
    """Omit one bank restore in a disposable copy of the checked kernel."""
    segments, _ = segments_for(image, "aarch64")
    code = segments[0][1]
    raw = image.read_bytes()
    start = raw.index(code)
    # LDR ZA[W12,0], LDR ZT0, LDR Z31 and LDR P15 from the spill area.
    # ZT0 also occurs in the initial product, before the ZA restore.
    pos = 0
    for name, op in (("za", 0xe1000120), ("zt0", 0xe11f8120), ("z31", 0x85835d3f),
                     ("p15", 0x85811d2f)):
        word = struct.pack("<I", op)
        require(code.count(word, pos) == 1, f"expected a single {name} restore")
        pos = code.index(word, pos)
        require(pos % 4 == 0, "unaligned tile instruction")
        broken = bytearray(raw)
        struct.pack_into("<I", broken, start+pos, 0xd503201f)  # NOP
        test = image.with_name(f"no-{name}.elf")
        test.write_bytes(broken)
        result, trace = run_arm(test, "max")
        log = trace.read_text()
        require(result.stdout.endswith(b"Translation  TG0=16KiB  TTBR0=48bit\n!")
                and "to AArch64 EL0" not in log and "handled as PSCI" in log,
                f"missing {name} restore went undetected")
        if name in ("za", "zt0"):
            require(log.count("...from EL1 to EL1") == log.count("0x5600005a") == 1
                    and "[IRQ]" not in log, f"incorrect {name} refusal point")
        else:
            supervisor_events(log, True, "IRQ")
    print("AArch64 caught missing ZA, ZT0, Z31 and P15 restores before EL0")


def boot_arm(image, cpu, negative, *, arm16=False, stage1=None, damaged=False):
    result, trace = run_arm(image, cpu, stage1)
    prefix = SPLASH.read_bytes() + b"Nocturne  AArch64 EL1  GICv3\n"
    if damaged:
        require(stage1 and result.stdout == b"!" and "from EL0" not in trace.read_text(),
                "corrupt handoff did not stop before EL0")
        print("AArch64 declined damaged firmware handoff before EL0")
        return
    if arm16 and cpu == "cortex-a72":
        require(result.stdout == b"!" and "from EL0" not in trace.read_text(),
                "unsupported translation granule reached user mode")
        print("AArch64 cortex-a72 declined TG0=16 KiB before EL0")
        return
    if arm16:
        prefix += b"Translation  TG0=16KiB  TTBR0=48bit\n"
    nested = re.search(rb"SME2  nested ZA and ZT0 restored  SVL=(128|256|512)\n", result.stdout)
    if arm16:
        prefix += nested[0] if nested else b"SME2  unavailable\n"
    poe = b"Isolation  POR_EL0\n"
    active = result.stdout.startswith(prefix + poe)
    if active:
        prefix += poe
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
    traps_el1 = supervisor_events(events, nested is not None, "IRQ")
    require(events.count("...from EL0 to EL1") == len(traps) - 1 - traps_el1,
            "unexpected supervisor trap")
    faults = [(int(esr, 16), int(far, 16)) for esr, far in re.findall(
        r"with ESR 0x24/0x(\w+)\n\.\.\.with FAR 0x(\w+)", events)]
    wanted = ([(0x9200000f, 0x9000000)] if negative else
              [(0x92000007, WINDOW), (0x9200004f, 0x400000),
               (0x9200000f if active else 0x92000007, WINDOW + (16384 if arm16 else PAGE))])
    require(faults == wanted and traps.count("Data Abort") == len(wanted),
            f"unexpected data aborts {faults!r}")
    if not negative:
        require(traps.count("IRQ") > int(nested is not None) and traps.count("SVC") > 50,
                "missing EL0 IRQ or syscall")
    mode = "POR_EL0" if active else "separate mapping"
    if arm16:
        mode += ", 16 KiB"
    if nested:
        mode += f", SME2 SVL={int(nested[1])}"
    print(f"AArch64 {cpu} ({mode}) passed, {traps.count('IRQ')} timer IRQs, {len(faults)} expected faults")
    return int(nested[1]) if nested else 0


def boot_x86(image, cpu, negative, *, la57=False):
    trace = image.with_suffix(".trace")
    qemu = os.environ.get("QEMU_X86_64", "qemu-system-x86_64")
    result = subprocess.run([qemu, "-machine", "pc", "-cpu", cpu, "-m", "128M", "-nic",
                             "none", "-monitor", "none", "-display", "none", "-serial",
                             "stdio", "-no-reboot", "-kernel", image, "-device",
                             "isa-debug-exit,iobase=0xf4,iosize=0x04", "-d", "int,guest_errors",
                             "-D", trace], timeout=20, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE)
    if la57 and cpu == "qemu64":
        require(result.returncode == 67 and not result.stdout, "accepted LA57 without CPU support")
        print("x86_64 declined five-level boot on qemu64 before enabling paging")
        return
    levels = 5 if la57 else 4
    prefix = SPLASH.read_bytes() + f"Nocturne  x86-64  IDT  PML{levels}\n".encode()
    pku = cpu == "max"
    if pku:
        prefix += b"Isolation  PKRU\n"
    expected = (b"!" if negative else
                b"Init  CPL3 capability, unmap, RX and timer checks passed\n"
                b"Nucleus  donation retired\n")
    require(result.returncode == (65 if negative else 33) and result.stdout == prefix + expected,
            f"{cpu} exit {result.returncode}, console tail {result.stdout[-150:]!r}")
    events = trace.read_text()
    traps = [line for line in events.splitlines() if ": v=" in line]
    # The timer can interrupt either of two nested calls. Page faults
    # happen before them, and INT 0x80 runs at the top or inside both.
    top, outer, inner = (f" SP=001b:{STACK_TOP-depth:016x}" for depth in (0, 8, 16))
    require(all(" cpl=3 " in line and " IP=0023:0000000000400" in line and
                (top in line or (not negative and (
                    ("v=20 " in line and (outer in line or inner in line))
                    or ("v=80 " in line and inner in line))))
                for line in traps), "unexpected user trap frame")
    faults = [(int(code, 16), int(cr2, 16)) for code, cr2 in re.findall(
        r"v=0e e=(\w+) i=0 .*? CR2=(\w+)", events)]
    wanted = [(5, 0x100000)] if negative else [(4, WINDOW), (7, 0x400000),
                                                   (37 if pku else 4, WINDOW + PAGE)]
    if la57 and not negative:
        wanted.append((4, (1 << 48) + 0x400000))
    irq = events.count("v=20 e=0000 i=0")
    calls = events.count("v=80 e=0000 i=1")
    require(faults == wanted and len(traps) == irq + calls + len(wanted),
            f"unexpected IDT traps, page faults {faults!r}")
    if not negative:
        require(irq > 0 and calls > 50, "missing IRQ or syscall")
        require(all(any(inner in line and vector in line for line in traps)
                    for vector in ("v=20 ", "v=80 ")), "missing nested IRQ or syscall")
    mode = "PKRU" if pku else "separate mapping"
    print(f"x86_64 {cpu} (PML{levels}, {mode}) passed, {irq} timer IRQs, {len(faults)} expected faults")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["build", "test"])
    parser.add_argument("arch", choices=LAYOUTS)
    parser.add_argument("--arm16", action="store_true", help="build for a 16 KiB translation granule")
    parser.add_argument("--la57", action="store_true", help="build with five-level x86-64 paging")
    parser.add_argument("-o", type=Path)
    args = parser.parse_args()
    if args.arm16 and (args.arch != "aarch64" or args.mode != "build"):
        parser.error("--arm16 requires build aarch64")
    if args.la57 and (args.arch != "x86_64" or args.mode != "build"):
        parser.error("--la57 requires build x86_64")
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        board = compile_board(work, args.arch)
        if args.mode == "build":
            suffix = "-16k" if args.arm16 else "-la57" if args.la57 else ""
            image = args.o or ROOT / f"build/nocturne-{args.arch}{suffix}.elf"
            image.parent.mkdir(exist_ok=True, parents=True)
            bootable = link(work, args.arch, image, board, False, arm16=args.arm16, la57=args.la57)
            print(f"Built {bootable}")
            return
        for bad in (False, True):
            image = work / ("negative.elf" if bad else "kernel.elf")
            bootable = link(work, args.arch, image, board, bad)
            if args.arch == "aarch64":
                for cpu in ("cortex-a72", "max"):
                    boot_arm(bootable, cpu, bad)
                large = link(work, args.arch, image, board, bad, arm16=True)
                svl = boot_arm(large, "max", bad, arm16=True)
                if not bad:
                    boot_arm(large, "cortex-a72", bad, arm16=True)
                    if svl:
                        damaged_tiles(large)
                        for cap, flags in ((128, "sme256=off,sme512=off"), (256, "sme512=off"), (0, "sme=off")):
                            require(boot_arm(large, "max,"+flags, False, arm16=True) == cap,
                                    "incorrect streaming vector length or feature fallback")
            else:
                for cpu in ("qemu64", "max"):
                    boot_x86(bootable, cpu, bad)
                large = link(work, args.arch, image, board, bad, la57=True)
                boot_x86(large, "max", bad, la57=True)
                if not bad:
                    boot_x86(large, "qemu64", False, la57=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build a standalone QEMU virt kernel and audit its ELF and actual trap trace."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

from capsule_layout import MAX_TEXT, PAGE, WINDOW, load_size, peer_base, valid_peer

ROOT = Path(__file__).resolve().parent.parent
SPLASH = ROOT / "brand/boot.txt"
BOARD = ROOT / "nucleus/rv64"
ARCH = BOARD / "arch"
NEGATIVE = ROOT / "tests/rv64/no-handler.S"
VESPER = os.environ.get("VESPER", "vesper")
QEMU = os.environ.get("QEMU_RV64", "qemu-system-riscv64")
RAM = 0x80000000
USER = RAM + 0x200000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def zig():
    return ["zig"] if shutil.which("zig") else [sys.executable, "-m", "ziglang"]


def compile_nucleus(work, *, quiet=False):
    interface = work / "rv64.json"
    # The C-ABI library target selects LP64D. There is no CRT, libc or OS
    # interface in the final link. The ELF checks below reject a dynamic link.
    subprocess.run([VESPER, "build", BOARD, "--lib", "--lib-name", "rv",
                    "--interface", interface, "--target", "riscv64gc-unknown-linux-gnu",
                    "--simple", "-o", work / "rv64.o"], check=True,
                   stdout=subprocess.DEVNULL if quiet else None)
    functions = json.loads(interface.read_text())["functions"]
    expected = {"vesper_rv_boot_entry": 2, "vesper_rv_prepare": 5}
    require(len(functions) == len(expected), "unexpected board exports")
    scalar = {"kind": "scalar", "name": "u64"}
    for fn in functions:
        require(expected.pop(fn["symbol"], None) == len(fn["params"]) and
                fn["result"] == scalar and not fn["result_pointer"] and
                all(p["ty"] == scalar and not p["pointer"] for p in fn["params"]),
                "an exported function no longer matches the assembly call site")


def audit(image, capsule=False, peer=False):
    raw = image.read_bytes()
    ident, kind, isa, version, pc, phoff, _, flags, _, size, count = struct.unpack_from(
        "<16sHHIQQQIHHH", raw)
    require(ident[:7] == b"\x7fELF\x02\x01\x01" and version == 1 and kind == 2 and
            isa == 243 and flags & 6 == 4 and pc == RAM, "invalid RV64 LP64D kernel")
    require(size == 56 and count == 4, "expected exactly four fixed load segments")
    last = RAM
    for index, perms in enumerate((5, 4, 6, 5)):
        typ, mode, offset, va, pa, filesz, memsz, align = struct.unpack_from(
            "<IIQQQQQQ", raw, phoff + index * size)
        require(typ == 1 and mode == perms and va == pa and pa % PAGE == 0 and
                align >= PAGE and offset % align == va % align and
                0 < filesz <= memsz and offset + filesz <= len(raw),
                f"bad segment {index} permissions or bounds")
        require(pa >= last and (index != 0 or pa == RAM), "overlap or missing entry")
        last = pa + memsz
        if index < 3:
            require(last <= USER, "kernel overlaps user image")
        else:
            require(pa == USER and filesz == memsz and load_size(memsz, capsule, peer),
                    "user image outside its slot")


def link(work, harts, init, image, disk=False, text=0, peer=0, *, display=False, network=False,
         keyboard=False, reflect=0):
    objects = [work / "rv64.o"]
    options = [f"-DNOCTURNE_SPLASH={json.dumps(str(SPLASH))}"]
    if reflect:
        require(valid_peer(peer, reflect, rv64=True) and reflect % 2 == 0
                and harts == 1 and not (disk or display or network or keyboard),
                "reflection requires an aligned entry and a serial capsule pair")
        options.append(f"-DNOCTURNE_REFLECT={reflect}")
        if not peer_base(peer):
            options.append("-DNOCTURNE_LOW")
    if keyboard:
        import guest_keyboard
        require(display and peer > 0, "keyboard requires the graphical console")
        options.append("-DNOCTURNE_KEYBOARD")
        objects.extend(guest_keyboard.driver(work, "riscv64", network=network))
    if network:
        import nic
        require(0 < peer and disk in (False, "volume-ro", "volume-rw"), "invalid network grant")
        options.append("-DNOCTURNE_NIC")
        objects.extend(nic.driver(work, "riscv64"))
    if display:
        from ramfb import driver
        require(0 < peer and disk in (False, "volume-ro", "volume-rw"), "invalid display grant")
        options.append("-DNOCTURNE_DISPLAY")
        objects.extend(driver(work, "riscv64", keyboard=keyboard))
    if peer:
        require(0 < text <= MAX_TEXT and valid_peer(peer, reflect, rv64=True), "invalid capsule pair")
        options.append(f"-DWORKER_TEXT={peer:#x}")
    if text:
        require(0 < text <= MAX_TEXT, "invalid capsule size")
        options.append(f"-DCAPSULE_TEXT={text}")
    if disk:
        options.append("-DDISK_TEST")
        if disk in ("volume-ro", "volume-rw"):
            require(text > 0, "volume requires an admitted task")
            options.append("-DVOLUME_RW" if disk == "volume-rw" else "-DVOLUME_RO")
        elif disk not in ("virtio", "nvme", "nvme-4k"):
            raise ValueError("unknown controller grant")
        if disk in ("nvme", "nvme-4k"):
            options.append("-DNVME_TEST")
        if disk == "nvme-4k":
            options.append("-DNVME_DENY")
    for path in [ARCH / "start.S", ARCH / "trap.S", ARCH / "disk.S", init]:
        target = work / f"{path.stem}-{harts}-{disk}-{text}-{peer}.o"
        subprocess.run([*zig(), "cc", "-target", "riscv64-linux-gnu", "-ffreestanding",
                        "-nostdlib", "-g0", *options, f"-DHARTS={harts}", "-c", path, "-o", target],
                       check=True)
        objects.append(target)
    subprocess.run([*zig(), "ld.lld", "-m", "elf64lriscv", "-static", "--gc-sections",
                    "--no-relax", "-T", ARCH / "virt.ld", *objects, "-o", image], check=True)
    audit(image, bool(text), bool(peer))


NVME_EVENTS = ("mmio_start_success", "admin_cmd", "io_cmd", "read", "write", "mmio_stopped")


def check_nvme(lines, device):
    # Use QEMU's device observations as an independent witness. The
    # guest cannot satisfy this check with UART output or CPU stores.
    observed = []
    for line in lines:
        event = line.split()[0].removeprefix("pci_nvme_")
        fields = {k: int(v, 0) for k, v in
                  re.findall(r"\b(cid|sqid|nsid|opc|nlb|count|lba) (0x[\da-f]+|\d+)\b", line)}
        observed.append((event, fields))
    identify = [("mmio_start_success", {}), ("admin_cmd", dict(cid=1, sqid=0, opc=6))]
    stopped = ("mmio_stopped", {})
    if device == "nvme-4k":
        require(observed == [*identify, stopped], "a declined namespace reached an I/O queue")
        return
    expected = []
    for op, name in [(2, "read"), (1, "write")]:
        expected.extend(identify)
        expected.extend(("admin_cmd", dict(cid=cid, sqid=0, opc=opcode))
                        for cid, opcode in enumerate((9, 5, 1), start=2))
        expected.extend([("io_cmd", dict(cid=1, nsid=1, sqid=1, opc=op)),
                         (name, dict(cid=1, nsid=1, nlb=1, count=512, lba=0)), stopped])
    require(observed == expected, f"unexpected NVMe controller trace {observed[:20]}")


def boot(image, harts, negative=False, disk=None, device="virtio"):
    trace = image.with_suffix(".trace")
    devices = []
    if disk is not None:
        devices = ["-drive", f"if=none,format=raw,file={disk},id=disk0"]
        if device == "virtio":
            devices += ["-global", "virtio-mmio.force-legacy=false",
                        "-device", "virtio-blk-device,drive=disk0,bus=virtio-mmio-bus.0"]
        else:
            require(device in ("nvme", "nvme-4k"), "unsupported test controller")
            size = 4096 if device == "nvme-4k" else 512
            devices += ["-device", "nvme,drive=disk0,serial=NOCTURNE,bus=pcie.0,addr=1.0,"
                        f"logical_block_size={size},physical_block_size={size}"]
            for event in NVME_EVENTS:
                devices += ["-trace", "enable=pci_nvme_"+event]
    result = subprocess.run([QEMU, "-machine", "virt", "-cpu", "rv64", "-m", "128M",
                             "-smp", str(harts), "-nographic", "-monitor", "none",
                             "-serial", "stdio", "-bios", "none", "-kernel", image, *devices,
                             "-d", "int,guest_errors", "-D", trace],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=30)
    output = result.stdout.decode("ascii")
    print(output, end="\n" if negative else "", flush=True)
    require(result.returncode == (14 if negative else 0), f"exit status {result.returncode}")
    greeting = SPLASH.read_text("ascii") + f"Nocturne  RV64 Sv48  harts={harts}\n"
    normal = ("Init  capability checks passed\n"
              "Init  unmap and protection faults delivered\n"
              "Init  timer and register round trip passed\n"
              "Nucleus  donation retired\n")
    if disk is not None:
        event = {"virtio": "VirtIO sector read and write passed",
                 "nvme": "NVMe sector read and write passed",
                 "nvme-4k": "unsupported NVMe namespace declined"}[device]
        normal = normal.replace("Init  unmap", f"Init  {event}\nInit  unmap")
    require(output == greeting + ("!" if negative else normal), "incomplete console transcript")
    faults, controller = [], []
    timer = ecalls = gates = 0
    call_pc = None
    in_window = False
    returned = False
    for line in trace.read_text().splitlines():
        if line.startswith("pci_nvme_"):
            controller.append(line)
            continue
        match = re.search(r"hart:(\d+), async:(\d), cause:([0-9a-f]+), "
                          r"epc:0x([0-9a-f]+), tval:0x([0-9a-f]+)", line)
        require(match, f"unexpected QEMU event {line}")
        hart, asynchronous, cause, pc, addr = (int(field, 16) for field in match.groups())
        require(hart == 0, "unexpected secondary trap")
        if not asynchronous and cause == 9:
            if call_pc is None:
                call_pc = pc
            require(pc == call_pc and RAM <= pc < RAM + PAGE and addr == 0,
                    "wrong supervisor call site")
            require(in_window == returned, "unpaired PMP exchange")
            in_window = not in_window
            returned = False
            gates += 1
            continue
        require(0x400000 <= pc < 0x401000 and not returned, "trap outside init or leaked PMP")
        returned = in_window
        if asynchronous:
            require(cause == 5, "unexpected interrupt")
            timer += 1
        elif cause == 8:
            ecalls += 1
        else:
            faults.append((cause, addr))
    require(not in_window and (gates == 0 if negative else gates >= 4),
            "missing PMP transitions or failure to restore previous mode")
    if device.startswith("nvme"):
        check_nvme(controller, device)
    else:
        require(not controller, "unexpected controller event")
    expected = [(13, 0x10000000)] if negative else [(13, WINDOW), (15, RAM), (5, WINDOW + PAGE)]
    require(faults == expected, f"unexpected faults {faults}")
    require(ecalls == 0 if negative else timer > 0 and ecalls > 10, "missing trap coverage")


def block_test(work, image, device):
    link(work, 2, ARCH / "init.S", image, disk=device)
    disk = work / "disposable.raw"
    initial = struct.pack("<Q", 0x1122334455667788) * 64 + bytes([0xA5]) * (1024 * 1024 - 512)
    disk.write_bytes(initial)
    boot(image, 2, disk=disk, device=device)
    expected = bytearray(initial)
    if device != "nvme-4k":
        struct.pack_into("<Q", expected, 0, 0x734678AB)
        struct.pack_into("<q", expected, 504, ~0x734678AB)
    require(disk.read_bytes() == expected, "unexpected contents after block DMA")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("--harts", type=int, choices=range(1, 5), default=2)
    build.add_argument("-o", type=Path, default=Path("build/nocturne.elf"))
    sub.add_parser("test")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        compile_nucleus(work)
        image = work / "kernel.elf"
        if args.command == "build":
            link(work, args.harts, ARCH / "init.S", image)
            args.o.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(image, args.o)
            print(f"Built {args.o} for {args.harts} hart(s)")
        else:
            for count in (1, 2, 4):
                link(work, count, ARCH / "init.S", image)
                boot(image, count)
            for device in ("virtio", "nvme", "nvme-4k"):
                block_test(work, image, device)
            link(work, 1, NEGATIVE, image)
            boot(image, 1, negative=True)
            print("RV64 image, trap traces and unhandled fault control passed.")


if __name__ == "__main__":
    main()

"""Build the serial x86-64 firmware payload and verify its EFI entry point."""
from pathlib import Path
import re
import shutil
import struct
import subprocess
import zlib

from boot_abi import check_manifests
from native import compile_object
from rv64 import ROOT, require, zig

SOURCE = ROOT/"nucleus/uefi"
EXPORTS = {"uefi": ["bytes", "u64", "buffer"], "acpi": ["bytes", "u64"],
           "ecam": ["bytes", "u64", "u64"],
           "remapper": ["bytes", "u64"],
           "remappers": ["bytes", "u64", "word_buffer"],
           "domain": ["word_buffer", "u64", "u64"],
           "interrupts": ["word_buffer", "u64"],
           "window": ["word_buffer", "u64", "u64", "u64"],
           "covers": ["bytes", "u64", "u64", "u64", "u64"]}
CFLAGS = ["-ffreestanding", "-nostdlib", "-fno-builtin", "-fno-stack-protector",
          "-mno-red-zone", "-g0", "-Os", "-Wall", "-Wextra", "-Werror"]


def handoff(work, *, storage):
    """Called by the x86 port only when the firmware entry is requested."""
    # Callers also use this from a signer with binary output on stdout.
    boot = compile_object(ROOT/"nucleus/firmware", work, "boot", EXPORTS,
                          "x86_64-unknown-linux-gnu", quiet=True)
    check_manifests(work, "x86_64", ("boot",))
    objects = [boot]
    for name in ("handoff", "remap") if storage else ("handoff",):
        adapter = work/(name+".o")
        subprocess.run([*zig(), "cc", "-target", "x86_64-linux-gnu", *CFLAGS, "-mgeneral-regs-only",
                        "-c", SOURCE/(name+".c"), "-o", adapter], check=True)
        objects.append(adapter)
    return objects


def entry(elf):
    symbols = subprocess.check_output(["nm", "-n", elf])
    addresses = re.findall(rb"^([0-9a-f]+) T efi_entry$", symbols, re.M)
    require(len(addresses) == 1, "expected one x86-64 firmware entry")
    addr = int(addresses[0], 16)
    require(0x100000 <= addr < 0x200000, "firmware entry outside nucleus")
    return addr


def inspect(data):
    require(512 <= len(data) <= 48*1024 and data.startswith(b"MZ"), "invalid EFI application size or header")
    offset, = struct.unpack_from("<I", data, 60)
    require(64 <= offset <= len(data)-264 and data[offset:offset+4] == b"PE\0\0", "bad PE signature")
    machine, count = struct.unpack_from("<HH", data, offset+4)
    opt = offset+24
    magic, = struct.unpack_from("<H", data, opt)
    subsystem, = struct.unpack_from("<H", data, opt+68)
    require(machine == 0x8664 and count and magic == 0x20b and subsystem == 10,
            "expected x64 PE32+ EFI application")
    require(data[opt+120:opt+128] == bytes(8), "firmware loader has imports")


def install(work, image, esp):
    """Use an empty directory on a virtual disk. Nothing is installed on the host."""
    address = entry(image.with_suffix(".elf"))
    payload = image.read_bytes()
    loader = esp/"EFI/BOOT/BOOTX64.EFI"
    target = esp/"EFI/NOCTURNE/NOCTURNE.BIN"
    loader.parent.mkdir(parents=True)
    target.parent.mkdir()
    args = [f"-DIMAGE_BYTES={len(payload)}", f"-DIMAGE_CRC=0x{zlib.crc32(payload):08x}u",
            f"-DENTRY=0x{address:x}"]
    application(work, "loader", args, loader)
    target.write_bytes(payload)
    return loader, target


def application(work, name, args, loader):
    obj = work/(name+".obj")
    subprocess.run([*zig(), "cc", "-target", "x86_64-uefi", *CFLAGS, "-mno-stack-arg-probe", *args,
                    "-c", SOURCE/(name+".c"), "-o", obj], check=True)
    subprocess.run([*zig(), "lld-link", "/nologo", "/entry:efi_main", "/fixed:no", "/machine:x64",
                    "/subsystem:efi_application", "/nodefaultlib", "/timestamp:0",
                    f"/out:{loader}", obj], check=True)
    inspect(loader.read_bytes())


GUIDE = """Nocturne   /   x86-64 UEFI   /   Serial

On Ubuntu 24.04 install the emulator and its firmware.

  sudo apt install qemu-system-x86 ovmf python3
  cd x86_64
  sha256sum -c SHA256SUMS
  python3 boot.py

Wait for the vesh> prompt before typing. Try the following.

  prism sysinfo
  frame put "<h1>Evening</h1><p>From firmware to Vesh</p>"
  lumen
  prism pulse-top
  exit

The launcher boots QEMU q35 from a read-only FAT16 EFI System Partition
and makes a temporary copy of the OVMF variable store. Firmware messages
can precede the Nocturne banner. session.txt starts at handoff. The
default guest has no data volume, network or display grants.

To read the sample Oxbow volume from an emulated NVMe controller, run

  python3 boot.py --volume evening.oxbow

Try 'oxbow get welcome', 'oxbow load greeting', 'prism vscan e' and
'exit'. To edit a copy, explicitly grant write access to that file.

  cp evening.oxbow notes.oxbow
  python3 boot.py --volume notes.oxbow --write-volume

Try 'oxbow put note "evening sky"', then exit and reopen without the
write flag. Read the saved note with 'oxbow get note'. One session can
hold a data file at a time. The two nvme-*.img files are boot programs
with separate device grants. Always use boot.py to select the program.
The storage guests require scalable VT-d and interrupt remapping.
The launcher enables both on QEMU q35. Look for the VT-d line before
the prompt. The storage guest stops if the remapper is unavailable.

For other installations set OVMF_CODE and OVMF_VARS to matching
non-Secure-Boot firmware and variable files. QEMU_X86_64 can point
to your system emulator. No Vesper toolchain or KVM is needed.

Use this experimental unsigned image in QEMU only. The checksums
detect changes to the files. They do not authenticate the publisher.
"""


def check_session(disk):
    import uefi_boot
    from console_boot import SPLASH
    commands = (b'prism sysinfo\nframe put "<p>boot</p>"\nprism vscan o\nlumen\n'
                b"frame unmap\nframe show\nframe map\nprism pulse-top\n")
    trace = uefi_boot.run(disk, commands)
    require(re.match(rb"UEFI  extents=[1-9]\d*  reserved=6MiB\n"
                     rb"ACPI  enabled=1  ECAM=[1-9]\d*  DRHD=[1-9]\d*\n", trace),
            f"incomplete ACPI discovery {trace[:140]!r}")
    for expected in (b"PCIe  q35=1  NVMe=0\n", SPLASH.read_bytes(),
                     b"vesh @ uefi  wallet ", b"init@nocturne-uefi\n",
                     b"Nucleus:  Vesper  4 KiB pages\n",
                     b"Nocturne  x86-64  IDT  PML4", b"Selector: 129\n",
                     b"matches=2 4 5\n", b"Lumen  frame  page=1/1\n| boot\n",
                     b"frame show\nframe unavailable\n", b"preemptions="):
        require(expected in trace, f"UEFI console missing {expected[:48]!r}")
    return trace


def export(folder, disks, sample, trace):
    from hashlib import sha256
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    for source in [*disks, sample]:
        files.append(folder/source.name)
        shutil.copyfile(source, files[-1])
    digests = {disk.name: sha256(disk.read_bytes()).hexdigest() for disk in disks}
    launcher = folder/"boot.py"
    launcher.write_text((ROOT/"scripts/uefi_boot.py").read_text() + "\n"
                        + (ROOT/"scripts/guest_disk.py").read_text()
                        + f"\n\nif __name__ == '__main__':\n    main(attach, {digests!r})\n")
    launcher.chmod(0o755)
    files.extend([launcher, folder/"session.txt"])
    files[-1].write_bytes(trace)
    manifest = folder/"SHA256SUMS"
    manifest.write_text("".join(f"{sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in files))
    return [*files, manifest]


def make_disk(work, image, path):
    from efi_disk import assemble
    app, board = install(work, image, path.with_suffix(".esp"))
    path.write_bytes(assemble(app.read_bytes(), board.read_bytes()))
    return path


def check_vectors(events, commands):
    """One IRQ per SQ doorbell. Never count a polled CQE as delivery."""
    expected = [0]*4+[1]*commands if commands else [0]
    posted = re.findall(rb"pci_nvme_irq_msix .*?vector (\d+)\b", events)
    require([int(x) for x in posted] == expected, "wrong MSI-X queue or interrupt count")
    delivered = re.findall(rb"vtd_ir_remap index (\d+) trigger 0 vector (\d+) deliver 0 dest 0x0 mode 0\b",
                           events)
    require([(int(i), int(v)) for i, v in delivered] == [(i, 224+i) for i in expected]
            and events.count(b"vtd_ir_remap index ") == len(expected),
            "wrong VT-d interrupt index, vector or destination")
    requests = re.findall(rb"vtd_ir_remap_msi_req addr (0x[0-9a-f]+) data 0x0\b", events)
    require([int(x, 16) for x in requests] == [0xfee00010 + 32*i for i in expected],
            "wrong remappable MSI format")


def check_remapping(trace, elf):
    """Check the emulator's actual IOTLB fills between each pair of QI fences."""
    symbols = subprocess.check_output(["nm", "-n", elf])
    locations = re.findall(rb"^([0-9a-f]+) b disk_queue$", symbols, re.M)
    require(len(locations) == 1, "ambiguous NVMe queue")
    queue = int(locations[0], 16)
    start = re.search(rb"vtd_reg_dmar_root addr \S+ scalable 1\n", trace)
    require(start, "missing scalable-mode VT-d root")
    trace = trace[start.end():]
    require(b"vtd_dmar_fault" not in trace, "unexpected VT-d fault")
    blocks = trace.split(b"vtd_inv_desc_wait_sw")
    require(len(blocks) >= 4 and len(blocks) % 2 == 0, "incomplete VT-d grant")
    require(b"vtd_inv_qi_enable enabled 1" in blocks[0] and
            b"vtd_dmar_enable enable 1" in blocks[1] and b"vtd_ir_enable enable 1" in blocks[1],
            "translation or interrupt remapping inactive")
    for ordinal, block in enumerate(blocks):
        if ordinal:
            ack = re.match(rb".*? data 0x([0-9a-f]+)\n", block)
            require(ack and int(ack[1], 16) == ordinal, "incorrect invalidation sequence")
        require(block.count(b"vtd_inv_desc_iotlb_global") == int(ordinal != len(blocks)-1),
                "incomplete IOTLB invalidation")
        if not ordinal or ordinal % 2:
            require(b"vtd_iotlb_page_update" not in block and b"pci_nvme_" not in block
                    and b"vtd_ir_remap index " not in block,
                    "controller access outside VT-d grant")
            continue
        begin = block.find(b"pci_nvme_mmio_start_success")
        end = block.find(b"pci_nvme_mmio_stopped")
        require(0 < begin < end and block.count(b"pci_nvme_mmio_") == 2, "missing controller reset")
        expected = {queue: queue | 1, queue+4096: queue+4096 | 2, queue+16384: queue+16384 | 2}
        opcodes = re.findall(rb"pci_nvme_io_cmd .*?\bopc (0x[0-9a-f]+|[0-9]+)\b", block)
        check_vectors(block[begin:end], len(opcodes))
        for marker in (b"pci_nvme_irq_msix", b"vtd_ir_remap index ", b"vtd_ir_remap_msi_req"):
            require(marker not in block[:begin] and marker not in block[end:],
                    "interrupt outside active controller interval")
        if opcodes:
            expected.update({queue+8192: queue+8192 | 1, queue+12288: queue+12288 | 2,
                             0x480000: 0x480000 | int(opcodes[0], 0)})
        seen = {}
        for item in re.finditer(rb"vtd_iotlb_page_update .*?sid 0x28 iova (0x\w+) slpte (0x\w+) domain 0x1\n",
                                block):
            require(begin < item.start() < end, "mapping outside active controller interval")
            addr, bits = (int(x, 16) for x in item.groups())
            seen[addr & ~4095] = bits
            require(expected.get(addr & ~4095) == bits, "incorrect DMA page or direction")
        require(seen == expected and len(seen) == block.count(b"vtd_iotlb_page_update"),
                "unexpected VT-d source, domain or mapping")


def check_storage(base, work, loader):
    from console_boot import link_tasks
    from guest_disk import attach
    from oxbow import Volume
    from volume_boot import sample_volume
    import uefi_boot
    sample = sample_volume(base)
    trial = base/"scratch.oxbow"
    original = sample.read_bytes()
    trial.write_bytes(original)
    disks = []
    for index, grant in enumerate(("volume-ro", "volume-rw")):
        board = link_tasks(work, "x86_64", 1, loader, firmware=True, disk=grant)
        disk = make_disk(work, board, base/uefi_boot.NVME[index])
        disks.append(disk)
        trace = base/(grant+".trace")
        log = uefi_boot.session(disk, trial, bool(index), attach,
                                b'oxbow get greeting\noxbow put note "evening sky"\n', trace=trace)
        require(b"PCIe  q35=1  NVMe=1\n" in log and b"\nevening star\n" in log,
                f"missing NVMe read {log[-240:]!r}")
        raw = trace.read_bytes()
        check_remapping(raw, work/"board.elf")
        events = [int(x, 0) for x in re.findall(rb"pci_nvme_io_cmd .*?\bopc (0x[0-9a-f]+|[0-9]+)\b", raw)]
        require(2 in events and set(events) <= {0, 1, 2}, "missing or unexpected NVMe I/O")
        updates = [op for op in events if op != 2]
        if index:
            require(updates == [1, 0, 1, 0] and b"committed generation=" in log,
                    f"expected data and journal writes with flush, got {events}")
            with Volume(trial, background=False) as fs:
                require(fs.read("note") == b"evening sky", "NVMe write not recovered on host")
        else:
            require(not updates and b"volume read only" in log and trial.read_bytes() == original,
                    "read-only grant allowed NVMe writes")
    return disks, sample


def execute(args, service):
    import sys
    from tempfile import TemporaryDirectory
    from console_boot import Library, build, verify_abi
    from console_bundle import pack
    from guest_disk import attach
    import uefi_boot
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        work = base/"x86_64"
        loader = Library(ROOT/"astral/loader", base, "check", {"capsule": ["u64", "bytes"]},
                         quiet=args.mode == "run")
        grant = ("volume-rw" if args.write_volume else "volume-ro") if args.volume else False
        payload = build(work, "x86_64", 1, loader, service=service, firmware=True, disk=grant,
                        quiet=args.mode == "run")
        verify_abi(work, "x86_64", quiet=args.mode == "run")
        disk = make_disk(work, payload, base/uefi_boot.IMAGE)
        if args.mode == "run":
            result = uefi_boot.session(disk, args.volume, args.write_volume, attach)
            if result:
                sys.stdout.buffer.write(result)
            return
        trace = check_session(disk)
        print("x86_64 UEFI, ACPI, frame mapping and worker IPC passed")
        variants, sample = check_storage(base, work, loader)
        print("VT-d grants, interrupt remapping, NVMe write and flush order, and Oxbow recovery passed")
        if args.mode == "build" or args.output or args.archive:
            folder = (args.output or ROOT/"build/uefi")/"x86_64"
            files = export(folder, [disk, *variants], sample, trace)
            print(f"Boot image {files[0]}")
            if args.archive:
                digest = pack(args.archive, {"x86_64": files}, readme=GUIDE)
                print(f"{digest}  {args.archive}")

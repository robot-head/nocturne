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
           "domain": ["word_buffer", "u64", "u64"],
           "window": ["word_buffer", "u64", "u64", "u64"],
           "covers": ["bytes", "u64", "u64", "u64", "u64"]}
CFLAGS = ["-ffreestanding", "-nostdlib", "-fno-builtin", "-fno-stack-protector",
          "-mno-red-zone", "-g0", "-Os", "-Wall", "-Wextra", "-Werror"]


def handoff(work):
    """Called by the x86 port only when the firmware entry is requested."""
    boot = compile_object(ROOT/"nucleus/firmware", work, "boot", EXPORTS, "x86_64-unknown-linux-gnu")
    check_manifests(work, "x86_64", ("boot",))
    adapter = work/"handoff.o"
    subprocess.run([*zig(), "cc", "-target", "x86_64-linux-gnu", *CFLAGS, "-mgeneral-regs-only",
                    "-c", SOURCE/"handoff.c", "-o", adapter], check=True)
    return [boot, adapter]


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
    obj = work/"loader.obj"
    args = [f"-DIMAGE_BYTES={len(payload)}", f"-DIMAGE_CRC=0x{zlib.crc32(payload):08x}u",
            f"-DENTRY=0x{address:x}"]
    subprocess.run([*zig(), "cc", "-target", "x86_64-uefi", *CFLAGS, "-mno-stack-arg-probe", *args,
                    "-c", SOURCE/"loader.c", "-o", obj], check=True)
    subprocess.run([*zig(), "lld-link", "/nologo", "/entry:efi_main", "/fixed:no", "/machine:x64",
                    "/subsystem:efi_application", "/nodefaultlib", "/timestamp:0",
                    f"/out:{loader}", obj], check=True)
    inspect(loader.read_bytes())
    target.write_bytes(payload)
    return loader, target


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
        events = [int(x, 0) for x in re.findall(rb"pci_nvme_io_cmd .*?\bopc (0x[0-9a-f]+|[0-9]+)\b",
                                                trace.read_bytes())]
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
        print("NVMe grants, write and flush order, and Oxbow recovery passed")
        if args.mode == "build" or args.output or args.archive:
            folder = (args.output or ROOT/"build/uefi")/"x86_64"
            files = export(folder, [disk, *variants], sample, trace)
            print(f"Boot image {files[0]}")
            if args.archive:
                digest = pack(args.archive, {"x86_64": files}, readme=GUIDE)
                print(f"{digest}  {args.archive}")

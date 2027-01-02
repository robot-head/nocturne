#!/usr/bin/env python3
"""Stand-alone launcher for the x86-64 Nocturne UEFI disk."""
from hashlib import sha256
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


IMAGE = "nocturne-x86_64-uefi.img"
NVME = ("nvme-ro.img", "nvme-rw.img")
PROMPT = b"vesh> "
RETIRED = b"Nucleus  donation retired\n"


def firmware(qemu):
    code, variables = os.environ.get("OVMF_CODE"), os.environ.get("OVMF_VARS")
    if code or variables:
        if not (code and variables and Path(code).is_file() and Path(variables).is_file()):
            raise ValueError("set OVMF_CODE and OVMF_VARS to a matching pair of firmware files")
        return Path(code), Path(variables)
    share = Path(qemu).resolve().parent.parent/"share"
    for folder in (Path("/usr/share/OVMF"), Path("/usr/share/edk2/ovmf"),
                   share/"qemu", Path("/usr/share/qemu")):
        for names in (("OVMF_CODE_4M.fd", "OVMF_VARS_4M.fd"), ("OVMF_CODE.fd", "OVMF_VARS.fd"),
                      ("edk2-x86_64-code.fd", "edk2-i386-vars.fd")):
            paths = tuple(folder/name for name in names)
            if all(path.is_file() for path in paths):
                return paths
    raise ValueError("install OVMF or set OVMF_CODE and OVMF_VARS")


def command(image, tmp, *, iommu=True):
    qemu = shutil.which(os.environ.get("QEMU_X86_64", "qemu-system-x86_64"))
    if not qemu:
        raise ValueError("install qemu-system-x86_64")
    code, template = firmware(qemu)
    variables = tmp/"vars.fd"
    shutil.copyfile(template, variables)

    def drive(path):
        return "format=raw,file="+str(path.resolve()).replace(",", ",,")

    return [qemu, "-machine", "q35", "-cpu", "max", "-m", "256M", "-smp", "1",
            "-no-reboot", "-display", "none", "-monitor", "none", "-nic", "none",
            "-chardev", "stdio,id=console,signal=off", "-serial", "chardev:console",
            "-device", "isa-debug-exit,iobase=0xf4,iosize=0x04",
            *(["-device", "intel-iommu,x-scalable-mode=on,aw-bits=39,intremap=on"] if iommu else []),
            "-drive", "if=pflash,unit=0,readonly=on,"+drive(code),
            "-drive", "if=pflash,unit=1,"+drive(variables),
            "-drive", "if=none,id=esp,readonly=on,"+drive(image),
            "-device", "virtio-blk-pci,drive=esp,bootindex=1,addr=06.0"]


def until(process, marker, *, timeout=120):
    """Wait through firmware console polling before sending guest bytes."""
    output = bytearray()
    end = time.monotonic()+timeout
    with selectors.DefaultSelector() as poll:
        poll.register(process.stdout, selectors.EVENT_READ)
        while marker not in output:
            if not poll.select(max(0, end-time.monotonic())):
                raise ValueError(f"UEFI boot timed out near {output[-140:]!r}")
            chunk = os.read(process.stdout.fileno(), 65536)
            if not chunk or len(output)+len(chunk) > 1 << 20:
                raise ValueError(f"incomplete firmware boot near {output[-140:]!r}")
            output.extend(chunk)
    return bytes(output)


def run(image, commands=None, *, iommu=True, devices=(), fds=()):
    if commands is None and not sys.stdin.isatty():
        commands = sys.stdin.buffer.read(65537)
    with TemporaryDirectory() as tmp:
        args = [*command(image, Path(tmp), iommu=iommu), *devices]
        if commands is None:
            status = subprocess.run(args, pass_fds=fds).returncode
            if status != 33:
                raise ValueError(f"unexpected supervisor exit {status}")
            return None
        if len(commands) > 65536:
            raise ValueError("serial input exceeds 64 KiB")
        if commands and not commands.endswith((b"\r", b"\n")):
            commands += b"\n"
        with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, pass_fds=fds) as process:
            try:
                start = until(process, PROMPT)
                output, _ = process.communicate(input=commands+b"exit\n", timeout=180)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
            if process.returncode != 33 or not output.endswith(RETIRED):
                raise ValueError(f"invalid UEFI retirement {process.returncode} near {output[-140:]!r}")
            # Strip the OVMF terminal escape codes from saved sessions.
            first = start.find(b"UEFI  extents=")
            if first < 0:
                raise ValueError("missing firmware handoff")
            return start[first:]+output


def session(image, volume, writable, attach, commands=None, *, trace=None):
    """Bind only the explicitly opened and locked data file to the NVMe slot."""
    if not volume:
        if writable:
            raise ValueError("--write-volume requires --volume")
        return run(image, commands)
    with attach(volume, arch="x86_64", nvme=True, writable=writable) as (devices, fds):
        if trace is not None:
            for event in ("pci_nvme_io_cmd", "pci_nvme_mmio_start_success", "pci_nvme_mmio_stopped",
                          "vtd_reg_dmar_root", "vtd_inv_qi_enable", "vtd_dmar_enable", "vtd_ir_enable",
                          "vtd_inv_desc_iotlb_global", "vtd_inv_desc_wait_sw", "vtd_iotlb_page_update",
                          "pci_nvme_irq_msix", "vtd_ir_remap", "vtd_ir_remap_msi_req",
                          "vtd_dmar_fault"):
                devices.extend(["-trace", "enable="+event])
            devices.extend(["-trace", "file="+str(trace).replace(",", ",,")])
        return run(image, commands, devices=devices, fds=fds)


def main(attach, digests):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--volume", type=Path, help="attach an existing Oxbow file as NVMe")
    parser.add_argument("--write-volume", action="store_true", help="allow changes to the data volume")
    args = parser.parse_args()
    if args.write_volume and not args.volume:
        parser.error("--write-volume requires --volume")
    name = NVME[int(args.write_volume)] if args.volume else IMAGE
    try:
        folder = Path(__file__).resolve().parent
        data = (folder/name).read_bytes()
        digest = sha256(data).hexdigest()
        if digest != digests[name] or f"{digest}  {name}" not in (folder/"SHA256SUMS").read_text().splitlines():
            raise ValueError("changed UEFI image")
        with TemporaryDirectory() as tmp:
            # Use the checked bytes even if the extracted file is replaced.
            disk = Path(tmp)/name
            disk.write_bytes(data)
            result = session(disk, args.volume, args.write_volume, attach)
        if result:
            sys.stdout.buffer.write(result)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"nocturne: {exc}")

"""Private GPT image and one-shot OVMF boot for two checked x86-64 generations."""
from dataclasses import dataclass
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
from uuid import UUID
from zlib import crc32

from efi_disk import FIRST, SECTOR, SECTORS, _fat16
from rv64 import require
import uefi
import uefi_boot

ESP = UUID("c12a7328-f81f-11d2-ba4b-00a0c93ec93b").bytes_le
PARTITION = UUID("0c30b102-4692-4b77-87b3-72bf01ba5d9c").bytes_le
DISK = UUID("5a7dab6e-2da6-49df-8309-8e4f37842a6d").bytes_le


def gpt(mbr):
    """Keep the FAT16 BPB and replace the partition map. Mirror both GPT structures."""
    require(len(mbr) == (FIRST+SECTORS)*SECTOR, "wrong ESP size")
    count = FIRST + SECTORS + 2048
    result = bytearray(count*SECTOR)
    result[FIRST*SECTOR:len(mbr)] = mbr[FIRST*SECTOR:]
    struct.pack_into("<B3sB3sII", result, 446, 0, b"\0\2\0", 0xee,
                     b"\xff"*3, 1, count-1)
    result[510:512] = b"\x55\xaa"
    table = bytearray(128*128)
    struct.pack_into("<16s16sQQQ72s", table, 0, ESP, PARTITION, FIRST, FIRST+SECTORS-1,
                     0, "Nocturne".encode("utf-16le"))
    for here, peer, base in ((1, count-1, 2), (count-1, 1, count-33)):
        address = here*SECTOR
        result[base*SECTOR:base*SECTOR+len(table)] = table
        struct.pack_into("<8sIIII4Q16sQIII", result, address, b"EFI PART", 0x10000, 92, 0, 0,
                         here, peer, 34, count-34, DISK, base, 128, 128, crc32(table))
        struct.pack_into("<I", result, address+16, crc32(result[address:address+92]))
    return bytes(result)


@dataclass(frozen=True)
class Generation:
    number: int
    loader: bytes
    board: bytes

    def files(self):
        require(type(self.number) is int and 1 <= self.number <= 4096, "invalid boot generation")
        require(len(self.board) == 0x540000, "wrong boot payload size")
        uefi.inspect(self.loader)
        name = f"GEN-{self.number:04}".encode()
        return ((name+b"EFI", self.loader), (name+b"BIN", self.board))


def disk(work, stable, trial):
    require(stable.number != trial.number, "current generation is already selected")
    files = stable.files() + trial.files()
    loader = work/"selector.efi"
    flags = [f"-DSTABLE_GEN={stable.number}", f"-DTRIAL_GEN={trial.number}"]
    uefi.application(work, "selector", flags, loader)
    return gpt(_fat16(loader.read_bytes(), files))


def command(image, tmp):
    args = uefi_boot.command(image, tmp)
    args.remove("-no-reboot")
    # The disk remains read-only. Only this VM's private VARS copy can change.
    return [*args, "-device", "ib700", "-action", "watchdog=reset",
            "-fw_cfg", "name=opt/nocturne/slots,string=NOCTAB01"]


def exercise(image, tmp, stable, trial, *, devices=(), fds=()):
    """Reach user space through BootNext or the previous BootOrder head.

    Wait for OVMF before sending serial input. The banner identifies the
    last handoff even if an earlier one failed after starting the kernel.
    The banner is a health signal. Both images need independent admission.
    """
    args = [*command(image, tmp), *devices]
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          pass_fds=fds) as process:
        try:
            # A recovery boot can cross two cold resets and a 30-second timer.
            start = uefi_boot.until(process, uefi_boot.PROMPT, timeout=240)
            output, _ = process.communicate(b"prism sysinfo\nexit\n", timeout=60)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
    require(process.returncode == 33 and b"Selector: 129\n" in output
            and output.endswith(uefi_boot.RETIRED), "incomplete A/B console session")
    require(start.count(b"Nocturne: trial armed via BootNext") == 1, "missing one-shot firmware selection")
    _, marker, kernel = start.rpartition(b"UEFI  extents=")
    require(marker and b"Nocturne  x86-64  IDT  PML4\n" in kernel, "invalid slot handoff")
    if f"\nAstral  generation={stable}  stable\n".encode() in kernel:
        return stable, start+output
    require(f"\nAstral  generation={trial}  trial\n".encode() in kernel, "unknown boot generation")
    return trial, start+output


class Fallback(ValueError):
    """The previously active generation booted successfully after a failed trial."""


@dataclass(frozen=True)
class Trial:
    volume: Path | None = None
    writable: bool = False

    def check(self, store, before, target):
        from astral_machine import read_plan
        require(store.arch == "x86_64" and before.current and before.current != target,
                "expected different current and trial x86-64 generations")
        require(not self.writable or self.volume is not None, "--write-volume requires --volume")
        access = 2 if self.writable else int(self.volume is not None)
        for generation in (before.current, target):
            plan = read_plan(store.package(generation), store.arch)
            require(plan.firmware and plan.access == access, "UEFI or volume grant mismatch")

    def confirm(self, store, before, target, evidence, checkpoint):
        """Replay the recovery option too. No persistent state changes here."""
        import astral_pcc
        from guest_disk import attach

        previous = astral_pcc.admit(store.selection(before.current), store.policy, store.arch, checkpoint)

        def generation(number, proof):
            root = store.rows[number-1][0]
            require(proof and proof.machine and proof.machine.plan.firmware and proof.machine.root == root,
                    "missing UEFI admission for boot option")
            return Generation(number, proof.machine.efi, proof.machine.image)

        stable, trial = generation(before.current, previous), generation(target, evidence)
        checkpoint()
        with TemporaryDirectory() as name:
            tmp = Path(name)
            image = tmp/"slots.img"
            image.write_bytes(disk(tmp, stable, trial))
            checkpoint()
            if self.volume is None:
                number, _ = exercise(image, tmp, stable.number, trial.number)
            else:
                with attach(self.volume, arch="x86_64", nvme=True, writable=self.writable) as (devices, fds):
                    number, _ = exercise(image, tmp, stable.number, trial.number, devices=devices, fds=fds)
        checkpoint()
        if number != trial.number:
            raise Fallback(f"UEFI trial {trial.number} failed, recovered generation {stable.number}")
        return dict(boot_next=trial.number, fallback=stable.number,
                    fallback_root=previous.machine.root.hex(), console="retired")

"""Explicit, descriptor-backed whole-volume grants to QEMU."""
from contextlib import contextmanager
import fcntl
import os
import stat


@contextmanager
def attach(path, *, writable=False, arch="riscv64"):
    """Keep the exact inode locked through guest shutdown, including reset."""
    if arch not in ("riscv64", "aarch64", "x86_64"):
        raise ValueError("unknown block transport")
    if arch == "x86_64":
        transport = ["-device", "virtio-blk-pci,drive=oxbow,disable-legacy=on,addr=05.0,write-cache=off"]
    else:
        transport = ["-global", "virtio-mmio.force-legacy=false", "-device",
                     "virtio-blk-device,drive=oxbow,write-cache=off,bus=virtio-mmio-bus.0"]
    fd = os.open(path, os.O_NOFOLLOW | os.O_NONBLOCK | (os.O_RDWR if writable else os.O_RDONLY))
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_size % 4096 != 0
                or not 11 <= info.st_size // 4096 <= 4096):
            raise ValueError("invalid Oxbow disk geometry")
        mode = "off" if writable else "on"
        yield (["-add-fd", f"fd={fd},set=1",
                "-blockdev", f"driver=file,node-name=source,filename=/dev/fdset/1,"
                             f"auto-read-only=off,read-only={mode}",
                "-blockdev", f"driver=raw,file=source,node-name=oxbow,read-only={mode}",
                *transport], (fd,))
    finally:
        os.close(fd)


def standalone(command, hashes):
    """Entry point appended to the copy distributed as volume.py."""
    import argparse
    from hashlib import sha256
    from pathlib import Path
    import subprocess

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("image", type=Path, help="existing Oxbow image")
    parser.add_argument("--write-volume", action="store_true",
                        help="grant the initial task write access to the whole image")
    args = parser.parse_args()
    board = Path(__file__).resolve().with_name("volume-rw.elf" if args.write_volume else "volume-ro.elf")
    try:
        if sha256(board.read_bytes()).hexdigest() != hashes[board.name]:
            parser.error(f"changed board image {board.name}")
        with attach(args.image, writable=args.write_volume) as (devices, fds):
            result = subprocess.run([*command, board, *devices], pass_fds=fds)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    return result.returncode

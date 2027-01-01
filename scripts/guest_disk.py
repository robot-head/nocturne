"""Explicit, descriptor-backed whole-volume grants to RV64 QEMU."""
from contextlib import contextmanager
import fcntl
import os
import stat

from rv64 import require


@contextmanager
def attach(path, *, writable=False):
    """Keep the exact inode locked through guest shutdown, including reset."""
    fd = os.open(path, os.O_NOFOLLOW | os.O_NONBLOCK | (os.O_RDWR if writable else os.O_RDONLY))
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_size % 4096 == 0
                and 11 <= info.st_size // 4096 <= 4096, "invalid Oxbow disk geometry")
        mode = "off" if writable else "on"
        yield (["-add-fd", f"fd={fd},set=1",
                "-blockdev", f"driver=file,node-name=source,filename=/dev/fdset/1,"
                             f"auto-read-only=off,read-only={mode}",
                "-blockdev", f"driver=raw,file=source,node-name=oxbow,read-only={mode}",
                "-global", "virtio-mmio.force-legacy=false", "-device",
                "virtio-blk-device,drive=oxbow,write-cache=off,bus=virtio-mmio-bus.0"], (fd,))
    finally:
        os.close(fd)

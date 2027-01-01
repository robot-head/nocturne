"""Read-only Oxbow recovery through the same Vesper code as the board."""
from dataclasses import dataclass
import fcntl
import os
import stat
from struct import Struct

import local_library
from oxbow import BLOCK, DATA

SUMMARY = Struct("<7Q")


@dataclass(frozen=True)
class Recovery:
    root: bytes
    volume: int
    blocks: int
    generation: int
    checkpoint: int
    primary: int
    retire: int
    free: int
    requests: int

    def info(self):
        return {"volume": self.volume, "blocks": self.blocks, "generation": self.generation,
                "checkpoint": self.checkpoint, "checkpoint_slot": self.primary,
                "retire_slots": [i for i in range(DATA) if self.retire >> i & 1],
                "first_free": self.free or None, "requests": self.requests}


def engine():
    return local_library.load("services/oxbow/inspect", "recovery",
                              {"recover": ("bytes", "u64", "buffer")},
                              ("services/oxbow/recovery", "services/oxbow/volume"))


def recover(data, volume=None):
    if volume is not None and (type(volume) is not int or not 0 < volume < 1 << 64):
        raise ValueError("invalid volume identity")
    if type(data) is not bytes or len(data) % BLOCK or not DATA < len(data)//BLOCK <= BLOCK:
        raise ValueError("invalid image length")
    reply = bytearray(BLOCK+SUMMARY.size)
    n = engine().call("recover", data, volume or 0, reply)
    if not 10 <= n <= 2490:
        raise ValueError("no consistent Oxbow checkpoint")
    return Recovery(bytes(reply[:BLOCK]), *SUMMARY.unpack_from(reply, BLOCK), n)


def verify(path, volume=None):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not DATA*BLOCK < info.st_size <= BLOCK*BLOCK:
            raise ValueError("invalid Oxbow image")
        raw = os.pread(fd, info.st_size, 0)
        if len(raw) != info.st_size:
            raise ValueError("incomplete Oxbow image")
    finally:
        os.close(fd)
    return recover(raw, volume)

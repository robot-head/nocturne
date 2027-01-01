"""Page-sized CXL migration frames through the Chorus software RNIC."""
from enum import IntEnum
from functools import lru_cache
import struct

import local_library


HEADER = struct.Struct("<4sQIQ")
PAGE = 4096
MAX_PAGES = 16


class Drop(IntEnum):
    NONE = 0
    BEFORE_WRITE = 1
    BEFORE_PERSIST = 2


class Lost(TimeoutError):
    def __init__(self, cut):
        super().__init__(f"no persist receipt at {cut.name}")
        self.cut = cut


@lru_cache(maxsize=1)
def engine():
    return local_library.load("pod/transfer", "podtransfer", {
        "valid": ("bytes", "u64", "u64"),
        "transfer": ("bytes", "u64", "u64", "u64", "buffer"),
    }, ("build/vesper/packages/vesper-chorus",))


def _check(group, sequence):
    if any(type(n) is not int or not 0 < n < 1 << 64 for n in (group, sequence)):
        raise ValueError("invalid group or p-log sequence")


def frame(group, sequence, pages):
    _check(group, sequence)
    if (type(pages) is not bytes or not 0 < len(pages) <= PAGE * MAX_PAGES
            or len(pages) % PAGE):
        raise ValueError("expected one to sixteen whole private pages")
    return HEADER.pack(b"NCXL", group, len(pages) // PAGE, sequence) + pages


def receive(group, sequence, wire):
    _check(group, sequence)
    if (type(wire) is not bytes or len(wire) > HEADER.size + PAGE * MAX_PAGES
            or not engine().call("valid", wire, group, sequence)):
        raise ValueError("unexpected CXL migration frame")
    return wire[HEADER.size:]


def write(group, sequence, pages, drop=Drop.NONE):
    """Return target data, still volatile. The caller must persist before ACK."""
    if not isinstance(drop, Drop):
        raise ValueError("unexpected transport fault")
    packet = frame(group, sequence, pages)
    destination = bytearray(len(packet))
    result = engine().call("transfer", packet, group, sequence, int(drop), destination)
    if result != 1 + int(drop):
        raise RuntimeError("RNIC failed to retire the complete exchange")
    if drop:
        if any(destination):
            raise RuntimeError("failed transfer exposed a partial frame")
        raise Lost(drop)
    return receive(group, sequence, bytes(destination))

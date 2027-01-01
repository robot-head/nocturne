"""Whole-path visibility and stable exclusive prefixes for a Vello draw list."""
from functools import lru_cache
from struct import Struct, unpack_from

import local_library
from glass_scan import scan

BIAS = 1 << 31
ROW = Struct("<7Q")
TILE = 16*ROW.size
MAX = 16384


@lru_cache(maxsize=1)
def engine():
    return local_library.load("vesperglass/tiles", "tiles", {
        "pack": ("words", "word_buffer"),
        "cull": ("words", "u64", "u64", "u64", "word_buffer"),
    }, ("prism/columns",))


def visible(descriptors, width, height):
    """Return sorted command ranges. Input bounds are signed Q24.8."""
    n = len(descriptors)
    if not n:
        return []
    if n > MAX or not 1 <= width <= MAX or not 1 <= height <= MAX:
        raise ValueError("invalid tile batch")
    rows = bytearray(n*ROW.size)
    for i, (x, y, r, b, start, end, paint) in enumerate(descriptors):
        if not all(type(p) is int and -BIAS <= p < BIAS for p in (x, y, r, b)):
            raise ValueError("unrepresentable draw extent")
        ROW.pack_into(rows, ROW.size*i, BIAS+x, BIAS+y, BIAS+r, BIAS+b, start, end, paint)
    count = (n+15)//16
    if count >= 16:
        total, prefixes = scan(rows, n, width, height)
    else:
        packed, prefixes = bytearray(count*TILE), bytearray(count*8)
        if engine().call("pack", bytes(rows), packed) != n:
            raise ValueError("invalid path descriptors")
        total = engine().call("cull", bytes(packed), n, width, height, prefixes)
    if total == 0:
        raise ValueError("invalid tile geometry")
    ranges = []
    for tile in range(count):
        span, = unpack_from("<Q", prefixes, tile*8)
        if span >> 16 != len(ranges):
            raise ValueError("non-contiguous tile prefix")
        mask = span & 65535
        while mask:
            lane = (mask & -mask).bit_length()-1
            if 16*tile+lane >= n:
                raise ValueError("inactive tile lane")
            start, end = unpack_from("<QQ", rows, (tile*16+lane)*ROW.size+32)
            ranges.append((start, end))
            mask &= mask-1
    if len(ranges)+1 != total:
        raise ValueError("incorrect visible path count")
    return ranges

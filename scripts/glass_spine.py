"""Borrow only the logical rows needed to populate a visible viewport."""
from functools import lru_cache
from struct import unpack_from

import local_library


@lru_cache(maxsize=1)
def engine():
    return local_library.load("vesperglass/spine", "spine", {
        "window": ("u64", "u64", "u64", "u64", "word_buffer"),
    })


def window(total, top, size, *, fold=(0, 0)):
    first, last = fold
    if (not all(type(n) is int and 0 <= n < 1 << 64 for n in (total, top, size, first, last))
            or size > 4096):
        raise ValueError("unrepresentable viewport")
    rows = bytearray(size*8)
    end = engine().call("window", total, top, first, last, rows)
    if not 0 < end <= size+1:
        raise ValueError("invalid fold or viewport")
    return unpack_from(f"<{end-1}Q", rows)

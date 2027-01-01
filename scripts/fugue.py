"""Checked, stackless in-order walk of causally ordered Fugue fragments."""
from functools import lru_cache
import struct

import local_library

ROW = struct.Struct("<7Q")
MAX = 65536
RIGHT = 1 << 32


@lru_cache(maxsize=1)
def engine():
    return local_library.load("workspace/fugue", "fugue", {
        "traverse": ("words", "word_buffer", "word_buffer"),
    })


def traverse(rows):
    """Return (full order with right-child flags, visible order), both 1-based."""
    n = len(rows)
    if n > MAX:
        raise ValueError("fragment quota exceeded")
    data = bytearray(n*ROW.size)
    for i, row in enumerate(rows):
        if len(row) != 7 or not all(type(x) is int and 0 <= x < 1 << 64 for x in row):
            raise ValueError("invalid fragment")
        ROW.pack_into(data, i*ROW.size, *row)
    edges, order = bytearray(24*(n+1)), bytearray(16*n)
    count = engine().call("traverse", bytes(data), edges, order)
    if not 1 <= count <= n+1:
        raise ValueError("bad fragment order, parent or visibility")
    return (struct.unpack_from(f"<{n}Q", order),
            struct.unpack_from(f"<{count-1}Q", order, 8*n))

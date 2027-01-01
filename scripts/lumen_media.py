"""Validate media replies at the VesperGlass boundary."""
from functools import lru_cache

import local_library

MAX_FRAME = (4 << 20)+16


@lru_cache(maxsize=1)
def reader():
    return local_library.load("lumen/media", "media", {
        "frame": ("bytes",), "glyphs": ("bytes", "bytes", "u64"),
    })


def dimensions(packet):
    if type(packet) is bytes and 20 <= len(packet) <= MAX_FRAME:
        dims = reader().call("frame", packet)
        if dims:
            return dims >> 32, dims & 0xffffffff
    raise ValueError("bad NDF1 image")

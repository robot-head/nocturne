"""A guest-local Wayland surface. The compositor owns all surrounding chrome."""
from dataclasses import dataclass
from functools import lru_cache
import struct

from astral_manifest import check
import local_library

HEADER = struct.Struct("<4IQII")
ARGB = 0x34325241
XRGB = 0x34325258
MAX_FRAME = 4 << 20
EXPORTS = {"step": ("word_buffer", "bytes", "word_buffer"),
           "mount": ("bytes", "u64", "u64")}


@lru_cache(maxsize=1)
def engine():
    return local_library.load("aegis/wayland", "wayland", EXPORTS, ("vesperglass",))


@dataclass(frozen=True)
class Surface:
    serial: int
    width: int
    height: int
    tint: int
    rgba: bytes


def import_frame(packet, session):
    check(type(packet) is bytes and HEADER.size <= len(packet) <= HEADER.size+MAX_FRAME,
          "invalid Linux surface length")
    header = packet[:HEADER.size]
    tint = engine().call("mount", header, len(packet)-HEADER.size, session)
    check(tint, "Wayland surface rejected")
    serial, width, height, fmt, _, _, _ = HEADER.unpack(header)
    src = memoryview(packet)[HEADER.size:]
    rgba = bytearray(len(src))
    rgba[0::4], rgba[1::4], rgba[2::4] = src[2::4], src[1::4], src[0::4]
    if fmt == XRGB:
        rgba[3::4] = bytes([255]) * (width * height)
    else:
        # wl_shm ARGB8888 uses premultiplied channels. Vello takes
        # straight alpha. Transparent pixels carry no client color.
        for i in range(0, len(src), 4):
            a = src[i+3]
            rgba[i+3] = a
            for j in range(i, i+3):
                rgba[j] = min(255, (rgba[j]*255 + a//2)//a) if a else 0
    return Surface(serial, width, height, tint, bytes(rgba))

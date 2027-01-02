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


def frame_scene(surface):
    """Rebuild the trusted margin around one validated client view."""
    from glass_art import icon, star
    from glass_chrome import BODY, INK, MUTED, TEXT, label, mono
    from glass_render import Scene
    w, h = surface.width, surface.height
    tint = f"{surface.tint:06x}"
    scene = Scene(w+16, h+48, tint)
    scene.rect(2, 2, w+12, h+44, BODY)
    if w >= 26:
        star(scene, 22, 21, 12, tint)
        star(scene, 22, 21, 5, INK)
    if w >= 133:
        label(scene, 43, 26, "Linux devbox", TEXT, 14, 1)
    elif w >= 72:
        label(scene, 41, 26, "Linux", TEXT, 13, 1)
    if w >= 220:
        mono(scene, w-64, 25, "WAYLAND", MUTED, 11)
        icon(scene, "lock", w-9, 13, 16, tint)
    scene.rect(7, 39, w+2, h+2, INK)
    frame = struct.pack("<4sIIHH", b"NDF1", w, h, 1, 0) + surface.rgba
    scene.image(8, 40, frame)
    return scene.finish()


def write_png(path, surface):
    from aegis_output import save
    from glass_render import Renderer, png
    batch = frame_scene(surface)
    pixels = bytearray(batch.width*batch.height*4)
    with Renderer() as device:
        device.draw(batch, pixels)
    save(path, png(batch.width, batch.height, pixels))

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
           "input": ("word_buffer", "bytes", "word_buffer"),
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


class Stream:
    """One presentation at a time over a private VirtIO serial port."""
    def __init__(self, present, seat=None):
        from time import monotonic_ns
        self.time = monotonic_ns
        self.started = self.time()
        self.present = present
        self.seat = seat
        self.buffer = bytearray()
        self.last = None
        self.count = 0
        self.closed = False

    def feed(self, data):
        check(not self.closed and data and len(data) <= 65536, "unexpected Wayland data")
        self.buffer.extend(data)
        if len(self.buffer) < 4:
            return
        size, = struct.unpack_from("<I", self.buffer)
        check(HEADER.size < size <= HEADER.size+MAX_FRAME and len(self.buffer) <= size+4,
              "invalid Wayland transfer")
        if len(self.buffer) != size+4:
            return
        surface = import_frame(bytes(memoryview(self.buffer)[4:]), 1)
        self.buffer.clear()
        check(self.last is None or surface.serial == self.last.serial, "Wayland surface changed")
        self.last = surface
        self.count += 1
        keep = self.present(surface)
        check(type(keep) is bool, "missing presentation decision")
        self.closed = not keep
        elapsed = (self.time()-self.started)//1_000_000
        return struct.pack("<II", int(keep), elapsed & 0xffffffff)

    def finish(self, status):
        if status:
            return None
        check(self.closed and self.last is not None and not self.buffer,
              "incomplete Wayland stream")
        return self.last

    def controls(self):
        if self.seat is None or self.closed or self.last is None or self.buffer:
            return b""
        events, self.closed = self.seat.take()
        return events+bytes(8) if self.closed else events


def frame_limit(number, *, wayland, stage2):
    """An explicit frame number selects the direct QEMU display port."""
    if number is None:
        return None
    check(wayland and not stage2, "--wayland-frame requires --wayland-png and direct QEMU")
    check(type(number) is int and 1 <= number <= 240, "frame number must be in 1..240")
    remaining = number

    def more(_):
        nonlocal remaining
        remaining -= 1
        return remaining > 0

    return more


def port_options(fd):
    return ["-device", "virtio-serial-pci,id=bridge,disable-legacy=on",
            "-chardev", f"socket,id=surface,fd={fd}",
            "-device", "virtserialport,bus=bridge.0,nr=1,chardev=surface,name=org.nocturne.display"]

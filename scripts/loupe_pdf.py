"""One Poppler page, with only the input and output descriptors usable during decode."""
import ctypes as c
import errno
import math
import os
import resource
import struct
import sys

I, U, D, P = c.c_int, c.c_uint, c.c_double, c.c_void_p


def bind(lib, name, result, *args):
    f = getattr(lib, name)
    f.restype, f.argtypes = result, args
    return f


def confine():
    class Arg(c.Structure):
        _fields_ = (("index", U), ("op", I), ("a", c.c_uint64), ("b", c.c_uint64))

    sec = c.CDLL("libseccomp.so.2")
    create = bind(sec, "seccomp_init", P, U)
    resolve = bind(sec, "seccomp_syscall_resolve_name", I, c.c_char_p)
    rule = bind(sec, "seccomp_rule_add_array", I, P, U, I, U, c.POINTER(Arg))
    load = bind(sec, "seccomp_load", I, P)
    prctl = bind(c.CDLL(None), "prctl", I, I, c.c_ulong, c.c_ulong, c.c_ulong, c.c_ulong)
    # SCMP_ACT_ERRNO. Unsupported calls cannot open paths, connect, or spawn.
    ctx = create(0x00050000 | errno.EPERM)
    if not ctx:
        raise OSError()

    def allow(name, *args):
        number = resolve(name.encode("ascii"))
        if number < 0 or rule(ctx, 0x7fff0000, number, len(args), (Arg*len(args))(*args)):
            raise OSError()

    for name in ("exit", "exit_group", "brk", "munmap", "mremap", "madvise", "futex",
                 "rt_sigreturn", "rt_sigprocmask", "clock_gettime", "getrandom", "getpid", "gettid"):
        allow(name)
    # SCMP_CMP_EQ restricts input and output to their inherited descriptors.
    allow("read", Arg(0, 4, 0, 0))
    allow("write", Arg(0, 4, 1, 0))
    # SCMP_CMP_MASKED_EQ. Anonymous private storage only, never executable.
    allow("mmap", Arg(2, 7, 4, 0), Arg(3, 7, 0x2f, 0x22))
    allow("mprotect", Arg(2, 7, 4, 0))
    for which, ceiling in ((resource.RLIMIT_CORE, 0), (resource.RLIMIT_AS, 512 << 20),
                           (resource.RLIMIT_FSIZE, (4 << 20)+20),
                           (resource.RLIMIT_CPU, 6), (resource.RLIMIT_NOFILE, 3)):
        _, hard = resource.getrlimit(which)
        limit = ceiling if hard == resource.RLIM_INFINITY else min(hard, ceiling)
        resource.setrlimit(which, (limit, limit))
    if prctl(4, 0, 0, 0, 0) or prctl(38, 1, 0, 0, 0) or load(ctx):
        raise OSError()


def render(page, length):
    if not 1 <= page <= 4096 or not 1 <= length <= 32 << 20 or sys.byteorder != "little":
        raise ValueError()
    poppler = c.CDLL("libpoppler-glib.so.8")
    cairo = c.CDLL("libcairo.so.2")
    data = bind(poppler, "g_bytes_new_static", P, P, c.c_size_t)
    load = bind(poppler, "poppler_document_new_from_bytes", P, P, P, P)
    count = bind(poppler, "poppler_document_get_n_pages", I, P)
    select = bind(poppler, "poppler_document_get_page", P, P, I)
    size = bind(poppler, "poppler_page_get_size", None, P, c.POINTER(D), c.POINTER(D))
    draw = bind(poppler, "poppler_page_render", None, P, P)
    surface = bind(cairo, "cairo_image_surface_create_for_data", P, P, I, I, I, I)
    create = bind(cairo, "cairo_create", P, P)
    scale = bind(cairo, "cairo_scale", None, P, D, D)
    flush = bind(cairo, "cairo_surface_flush", None, P)
    status = bind(cairo, "cairo_status", I, P)
    confine()
    payload = bytearray(length)
    at = 0
    while at < length:
        chunk = os.read(0, min(length-at, 65536))
        if not chunk:
            raise ValueError()
        payload[at:at+len(chunk)] = chunk
        at += len(chunk)
    # Both buffers are pinned for this process's remaining lifetime.
    raw = (c.c_ubyte*length).from_buffer(payload)
    doc = load(data(raw, length), None, None)
    if not doc or not page <= (pages := count(doc)) <= 4096:
        raise ValueError()
    selected = select(doc, page-1)
    if not selected:
        raise ValueError()
    w, h = D(), D()
    size(selected, c.byref(w), c.byref(h))
    if not 0 < w.value <= 100000 or not 0 < h.value <= 100000:
        raise ValueError()
    zoom = 1024 / max(w.value, h.value)
    width, height = (min(1024, math.ceil(value*zoom)) for value in (w.value, h.value))
    pixels = bytearray(b"\xff"*(4*width*height))
    storage = (c.c_ubyte*len(pixels)).from_buffer(pixels)
    image = surface(storage, 0, width, height, 4*width)
    ctx = create(image)
    scale(ctx, zoom, zoom)
    draw(selected, ctx)
    flush(image)
    if status(ctx) != 0:
        raise ValueError()
    # Cairo's opaque white backing leaves BGRA8 in memory.
    pixels[0::4], pixels[2::4] = pixels[2::4], pixels[0::4]
    return struct.pack("<I4sIIHH", pages, b"NDF1", width, height, 1, 0)+pixels


if __name__ == "__main__":
    try:
        packet = memoryview(render(int(sys.argv[1]), int(sys.argv[2])))
        while packet:
            packet = packet[os.write(1, packet):]
    except Exception:
        os._exit(1)
    os._exit(0)

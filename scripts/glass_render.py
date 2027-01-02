"""Record a bounded NVG1 command buffer for the offscreen Vello port."""
from contextlib import contextmanager
from dataclasses import dataclass
import math
import os
from pathlib import Path
import select
import struct
import subprocess
import time
import zlib

from glass_tiles import MAX, visible
from lumen_media import MAX_FRAME, dimensions
from rv64 import ROOT

HEADER = struct.Struct("<4s5I")
COMMAND = struct.Struct("<II8i")
POSITION = struct.Struct("<Iii")
MAX_GLYPHS = 65536
FONT_ROOT = Path("/usr/share/fonts/truetype")


def _find_font(*candidates):
    for p in candidates:
        if p.is_file():
            return p
    return candidates[0]


def _default_fonts():
    home_fonts = Path.home() / "Library/Fonts"
    sys_fonts = Path("/Library/Fonts")
    return (
        _find_font(
            FONT_ROOT / "open-sans/OpenSans-Regular.ttf",
            home_fonts / "OpenSans-Regular.ttf",
            sys_fonts / "OpenSans-Regular.ttf",
            home_fonts / "OpenSans[wdth,wght].ttf",
            sys_fonts / "OpenSans[wdth,wght].ttf",
        ),
        _find_font(
            FONT_ROOT / "open-sans/OpenSans-Semibold.ttf",
            home_fonts / "OpenSans-SemiBold.ttf",
            home_fonts / "OpenSans-Semibold.ttf",
            sys_fonts / "OpenSans-SemiBold.ttf",
            sys_fonts / "OpenSans-Semibold.ttf",
            home_fonts / "OpenSans[wdth,wght].ttf",
            sys_fonts / "OpenSans[wdth,wght].ttf",
        ),
        _find_font(
            FONT_ROOT / "dejavu/DejaVuSansMono.ttf",
            home_fonts / "DejaVuSansMono.ttf",
            sys_fonts / "DejaVuSansMono.ttf",
        ),
    )


DEFAULT_FONTS = _default_fonts()


def check(ok):
    if not ok:
        raise ValueError("invalid Vello command")


def q8(n):
    check(math.isfinite(n) and -32768 <= n <= 32768)
    return round(n*256)


def color(paint):
    if isinstance(paint, str):
        check(len(paint) in (6, 8) and paint.isascii() and all(x in "0123456789abcdefABCDEF" for x in paint))
        paint = int(paint+("ff" if len(paint) == 6 else ""), 16)
    check(type(paint) is int and 0 <= paint < 1 << 32)
    return paint


def command(op, paint, *points):
    check(len(points) <= 8)
    return COMMAND.pack(op, color(paint), *map(q8, points), *([0]*(8-len(points))))


class Path2D:
    def __init__(self):
        self.records = []
        self.points = []

    def _record(self, opcode, points):
        check(opcode == 2 or self.records)
        check(len(self.records) < MAX)
        self.records.append(command(opcode, 0, *points))
        self.points.extend(zip(points[::2], points[1::2]))
        return self

    def move(self, x, y):
        return self._record(2, (x, y))

    def line(self, x, y):
        return self._record(3, (x, y))

    def quadratic(self, x1, y1, x, y):
        return self._record(4, (x1, y1, x, y))

    def cubic(self, x1, y1, x2, y2, x, y):
        return self._record(5, (x1, y1, x2, y2, x, y))

    def close(self):
        return self._record(6, ())


@dataclass(frozen=True)
class Batch:
    packet: bytes
    width: int
    height: int
    submitted: int
    culled: int


class Scene:
    def __init__(self, width, height, background="101620"):
        check(all(type(x) is int and 1 <= x <= 4096 for x in (width, height)))
        self.width, self.height = width, height
        self.background = color(background)
        self._rows, self._boxes = [], []
        self._text = bytearray()
        self._images = self._glyphs = 0
        self._depth = self._peak = 0

    def _append(self, records, box=None, paint=0):
        start = len(self._rows)
        check(start+len(records) <= MAX)
        if box is None:
            # Clips and text consume state even if their ink is outside.
            bounds = (0, 0, 1, 1)
        else:
            x, y, r, b = box
            bounds = (math.floor(256*x), math.floor(256*y),
                      math.ceil(256*r), math.ceil(256*b))
            check(bounds[2] > bounds[0] and bounds[3] > bounds[1])
        self._boxes.append((*bounds, start, start+len(records), color(paint)))
        self._rows.extend(records)

    def rect(self, x, y, width, height, paint, radius=0):
        check(q8(width) > 0 and q8(height) > 0 and radius >= 0)
        draw = command(1, paint, x, y, width, height, radius)
        self._append([draw], (x, y, x+width, y+height), paint)

    def path(self, path, paint, *, stroke=None):
        check(len(path.points) >= 2)
        if stroke is None:
            finish, pad = command(7, paint), 1
        else:
            check(0 < q8(stroke) <= 512*256)
            # A stroked corner can extend beyond the control-point hull.
            finish, pad = command(8, paint, stroke), 1+stroke*8
        xs, ys = zip(*path.points)
        bounds = min(xs)-pad, min(ys)-pad, max(xs)+pad, max(ys)+pad
        self._append([*path.records, finish], bounds, paint)

    @property
    def _labels(self):
        return len(self._text)-self._images-self._glyphs*POSITION.size

    def glyphs(self, x, baseline, positions, paint, *, size=14, font=0):
        """Glyph ids bound to a display font, with pixel positions relative to the baseline."""
        check(type(font) is int and 0 <= font < 3 and 1 <= size <= 256)
        count = len(positions)
        check(0 < count <= 16384 and self._glyphs+count <= MAX_GLYPHS)
        encoded = bytearray()
        for index, dx, dy in positions:
            check(type(index) is int and 0 <= index < 65536)
            encoded.extend(POSITION.pack(index, q8(dx), q8(dy)))
        check(len(encoded) == count*POSITION.size)
        row = COMMAND.pack(15+font, color(paint), q8(x), q8(baseline), q8(size), 0, count, 0, 0, 0)
        self._append([row])
        self._text.extend(encoded)
        self._glyphs += count

    def label(self, x, baseline, value, paint, *, size=14, font=0, tracking=0):
        check(font in (0, 1, 2) and 1 <= size <= 256 and abs(tracking) <= 64)
        check(isinstance(value, str) and not any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in value))
        data = value.encode("utf-8")
        check(len(data)+self._labels <= 262144)
        row = COMMAND.pack(11+font, color(paint), q8(x), q8(baseline), q8(size), q8(tracking),
                           len(data), 0, 0, 0)
        self._append([row])
        self._text.extend(data)

    @property
    def image_bytes(self):
        return self._images

    def image(self, x, y, packet, *, width=None, height=None):
        w, h = dimensions(packet)
        width = w if width is None else width
        height = h if height is None else height
        check(q8(width) > 0 and q8(height) > 0 and self._images+len(packet) <= MAX_FRAME)
        row = COMMAND.pack(14, 0, q8(x), q8(y), q8(width), q8(height), len(packet), 0, 0, 0)
        # Like labels, image records must stay in the payload consumption order.
        self._append([row])
        self._images += len(packet)
        self._text.extend(packet)

    @contextmanager
    def clip(self, x, y, width, height, radius=0):
        check(self._depth < 16 and q8(width) > 0 and q8(height) > 0 and radius >= 0)
        self._append([command(9, 0, x, y, width, height, radius)])
        self._depth += 1
        self._peak = max(self._peak, self._depth)
        try:
            yield
        finally:
            self._depth -= 1
            self._append([command(10, 0)])

    def extend(self, part, *, max_commands=MAX, max_text=262144):
        """Place a balanced memoized layer on the same pixel grid.

        Labels, positioned glyphs and image bytes are consumed in stream order. Visibility ranges
        need rebasing. No mutable state or surface handle is shared.
        """
        check(part is not self and part._depth == 0 and self._depth+part._peak <= 16)
        check((self.width, self.height) == (part.width, part.height))
        check(len(part._rows) <= max_commands and part._labels+part._glyphs <= max_text)
        offset = len(self._rows)
        images = self._images + part._images
        check(images <= MAX_FRAME and offset+len(part._rows) <= MAX)
        check(self._labels+part._labels <= 262144)
        check(self._glyphs+part._glyphs <= MAX_GLYPHS)
        self._glyphs += part._glyphs
        self._images = images
        self._peak = max(self._peak, self._depth+part._peak)
        self._boxes.extend((x, y, r, b, first+offset, last+offset, paint)
                           for x, y, r, b, first, last, paint in part._boxes)
        self._rows.extend(part._rows)
        self._text.extend(part._text)

    def finish(self):
        check(self._depth == 0)
        keep = visible(self._boxes, self.width, self.height)
        records = b"".join(self._rows[i] for start, stop in keep for i in range(start, stop))
        n = len(records)//COMMAND.size
        header = HEADER.pack(b"NVG1", self.width, self.height, n, len(self._text), self.background)
        return Batch(header+records+self._text, self.width, self.height, n, len(self._rows)-n)


class Renderer:
    """One persistent Vello device. The frame sink owns the final pixels."""
    def __init__(self, *, fonts=DEFAULT_FONTS):
        driver = Path(os.environ.get("NOCTURNE_VELLO", ROOT/"build/vello/debug/nocturne-vello"))
        if not driver.is_file():
            raise FileNotFoundError("build the compute port with sh scripts/build-vello.sh")
        if any(not f.is_file() for f in fonts):
            raise FileNotFoundError("Open Sans and DejaVu Sans Mono are required")
        self.process = subprocess.Popen([driver, *fonts], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, bufsize=0)

    def draw(self, batch, target):
        check(len(target) == 4*batch.width*batch.height)
        fd = self.process.stdout.fileno()
        deadline = time.monotonic()+180
        part = memoryview(batch.packet)
        while part:
            remaining = max(0, deadline-time.monotonic())
            if not select.select([], [self.process.stdin], [], remaining)[1]:
                raise TimeoutError("renderer command queue stalled")
            n = os.write(self.process.stdin.fileno(), part[:4096])
            if n <= 0:
                raise BrokenPipeError("renderer command queue closed")
            part = part[n:]
        with memoryview(target) as pixels:
            offset = 0
            while offset < len(target):
                remaining = max(0, deadline-time.monotonic())
                if not select.select([fd], [], [], remaining)[0]:
                    raise TimeoutError("renderer missed completion")
                n = os.readv(fd, [pixels[offset:]])
                if n <= 0:
                    raise BrokenPipeError("renderer stopped before scanout")
                offset += n

    def close(self):
        self.process.stdin.close()
        self.process.stdout.close()
        try:
            result = self.process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
            raise
        if result:
            raise RuntimeError("Vello port exited with an error")

    def __enter__(self):
        return self

    def __exit__(self, kind, *_):
        try:
            self.close()
        except RuntimeError:
            if kind is None:
                raise


def png(width, height, rgba):
    """Encode a virtual scanout as a lossless RGBA framebuffer capture."""
    check(len(rgba) == width*height*4)

    def chunk(tag, data):
        return struct.pack(">I", len(data))+tag+data+struct.pack(">I", zlib.crc32(tag+data))

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    stride = width*4
    rows = b"".join(b"\0"+bytes(rgba[i:i+stride]) for i in range(0, len(rgba), stride))
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR", header)+chunk(b"IDAT", zlib.compress(rows))+chunk(b"IEND", b"")

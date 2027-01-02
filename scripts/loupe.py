"""A bounded page source and a per-content WorkspaceDoc of normalized ink pins."""
import fcntl
from functools import lru_cache
import os
from pathlib import Path
import re
import secrets
import stat
import struct
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryFile

from blake3 import blake3
import local_library
from lumen_media import MAX_FRAME
from workspace_doc import Document

PDF_BYTES = 32 << 20
INK_BYTES = 1 << 20
TYPES = {".pdf": "PDF", ".ndf": "NDF1", ".ndf1": "NDF1", ".webp": "WebP", ".obu": "AV1"}
RECORD = re.compile(r"([+-])([0-9a-f]{16})([0-9a-f]{12})([0-3])\n")


@lru_cache(maxsize=1)
def engine():
    return local_library.load("loupe", "loupe",
                              {"page": ("bytes", "u64", "u64", "u64"),
                               "pin": ("u64",)*5, "place": ("u64",)*4}, ("lumen/media",))


def read(path, limit, *, private=False):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise ValueError("Loupe needs a bounded regular file")
        if private and (info.st_nlink != 1 or info.st_uid != os.geteuid() or info.st_mode & 0o077):
            raise PermissionError("Expected a private annotation file")
        data = f.read(limit+1)
        if len(data) != info.st_size:
            raise ValueError("Loupe source changed during read")
        return data


def pdf(source, page):
    if not source.startswith(b"%PDF-") or len(source) > PDF_BYTES or not 1 <= page <= 4096:
        raise ValueError("Invalid PDF input")
    with TemporaryFile() as output:
        cmd = (sys.executable, "-I", "-S", Path(__file__).resolve().with_name("loupe_pdf.py"),
               str(page), str(len(source)))
        try:
            result = subprocess.run(cmd, cwd="/", env={"LANG": "C"}, input=source, stdout=output,
                                    stderr=subprocess.DEVNULL, timeout=10)
        except subprocess.TimeoutExpired:
            raise ValueError("PDF page timed out") from None
        output.seek(0)
        raw = output.read(MAX_FRAME+5)
    if result.returncode or not 24 <= len(raw) <= MAX_FRAME+4:
        raise ValueError("Cannot render PDF with the confined Poppler worker")
    return struct.unpack_from("<I", raw)[0], raw[4:]


def decode(kind, data, number, media=None):
    if kind == "PDF":
        pages, packet = pdf(data, number)
    elif kind == "NDF1":
        pages, packet = 1, data
    elif kind in ("WebP", "AV1"):
        mime = "image/webp" if kind == "WebP" else "video/av1"
        if media is None:
            from lumen_codecs import Media
            with Media() as guest:
                return decode(kind, data, number, guest)
        pages, packet = 1, media.image(mime, data).packet
    else:
        raise ValueError("Use a PDF, NDF1, WebP or AV1 file")
    dims = engine().call("page", packet, number, pages, 0)
    if not dims:
        raise ValueError("Invalid page or image frame")
    return pages, dims >> 32, dims & 0xffffffff, packet


def inventory(doc, pages):
    text = doc.text
    if len(text) > 512*31:
        raise ValueError("Annotation budget exceeded")
    pins, deleted = {}, set()
    at = 0
    while at < len(text):
        match = RECORD.match(text, at)
        if not match:
            raise ValueError("Bad ink record")
        op, key, ref, color = match.groups()
        pin = int(ref, 16), int(color)
        if not 1 <= pin[0] <= pages << 32 or pins.setdefault(key, pin) != pin:
            raise ValueError("Bad ink position")
        if op == "-":
            deleted.add(key)
        at = match.end()
    return {key: pin for key, pin in pins.items() if key not in deleted}


class Ink:
    def __init__(self, source, pages, path=None):
        self.pages, self.path = pages, path
        tag = blake3(b"Nocturne/Loupe/1\0").update(source).digest(length=16)
        self.doc = Document(identity=tag)
        self.pins = {}
        self.sync()

    def _read(self, draft):
        try:
            data = read(self.path, INK_BYTES, private=True)
        except FileNotFoundError:
            return
        draft.receive(data)

    def sync(self):
        if self.path is not None:
            draft = self.doc.fork()
            self._read(draft)
            self.pins = inventory(draft, self.pages)
            self.doc = draft

    def _edit(self, record):
        # An accepted local edit must survive the sidecar write and any
        # concurrent branches before it replaces the visible projection.
        draft = self.doc.fork()
        draft.edit(len(draft.text), 0, record)
        if self.path is None:
            self.pins = inventory(draft, self.pages)
            self.doc = draft
            return
        parent = os.open(self.path.parent, os.O_DIRECTORY | os.O_RDONLY)
        try:
            fcntl.flock(parent, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._read(draft)
            pins = inventory(draft, self.pages)
            wire = draft.export()
            if len(wire) > INK_BYTES:
                raise ValueError("Annotation file limit reached")
            temp = None
            try:
                with NamedTemporaryFile(dir=self.path.parent, delete=False) as f:
                    temp = Path(f.name)
                    f.write(wire)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(temp, self.path)
                temp = None
                os.fsync(parent)
            finally:
                if temp is not None:
                    temp.unlink(missing_ok=True)
            self.pins, self.doc = pins, draft
        finally:
            os.close(parent)

    def add(self, number, width, height, x, y, color):
        if not (1 <= number <= self.pages and 0 <= x < width and 0 <= y < height and 0 <= color <= 3):
            raise ValueError("Pin outside the page")
        place = engine().call("pin", number, width, height, x, y)
        if not place:
            raise ValueError("Invalid pin")
        key = secrets.token_hex(8)
        self._edit(f"+{key}{place:012x}{color}\n")
        return key

    def remove(self, key):
        place, color = self.pins[key]
        self._edit(f"-{key}{place:012x}{color}\n")

    def visible(self, number, width, height):
        for key, (place, color) in self.pins.items():
            result = engine().call("place", place, number, width, height)
            if result:
                yield key, (result-1) >> 32, (result-1) & 0xffffffff, color

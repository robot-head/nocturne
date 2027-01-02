"""GlassTerm host adapter. Immutable frames and a separate Chorus control lane."""
from contextlib import contextmanager
from dataclasses import dataclass
from enum import IntEnum
import fcntl
from functools import lru_cache
import mmap
import os
import secrets
import stat
import struct
import tempfile
from threading import Lock
import subprocess

import local_library
from rv64 import ROOT

MAX_BYTES = 1 << 20
HEADER = struct.Struct("<4sHQIIH")
TABLE, DIAG, PATHS, TEXT = range(1, 5)
SCHEMA = {DIAG: 0x3147414944, PATHS: 0x314c4954, TEXT: 0x38465455}
DATA_EXPORTS = {"inspect": ("bytes", "bytes", "u64"), "quarantine": ("bytes", "buffer", "u64")}
CONTROL_EXPORTS = {"explore": (), "exchange": ("u64", "u64", "u64")}
# Some CPython builds omit the Linux fcntl names. Linux uapi/fcntl.h
# assigns these values on the three Nocturne architectures.
ADD_SEALS = getattr(fcntl, "F_ADD_SEALS", 1033)
GET_SEALS = getattr(fcntl, "F_GET_SEALS", 1034)
SEALS = 0x0f  # SEAL | SHRINK | GROW | WRITE
_HAS_MEMFD = hasattr(os, "memfd_create")


def _new_page(name):
    if _HAS_MEMFD:
        return os.memfd_create(name, os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    with tempfile.TemporaryFile(prefix=f"{name}-") as page:
        return os.dup(page.fileno())


def _seal_page(fd):
    if _HAS_MEMFD:
        fcntl.fcntl(fd, ADD_SEALS, SEALS)
    else:
        # Signals a finished page. A writer can still hold an open fd.
        os.fchmod(fd, 0o400)


def _extent(handle):
    info = os.fstat(handle)
    if not stat.S_ISREG(info.st_mode) or not 0 <= info.st_size <= MAX_BYTES:
        raise ValueError("invalid Conduit page extent")
    return info


def _take_page(fd):
    """Keep a sealed Linux reference or a receiver-private snapshot."""
    if _HAS_MEMFD:
        handle = os.dup(fd)
        try:
            if fcntl.fcntl(handle, GET_SEALS) & SEALS != SEALS:
                raise ValueError("unsealed Conduit page")
            return handle, _extent(handle).st_size
        except BaseException:
            os.close(handle)
            raise
    with os.fdopen(os.dup(fd), "rb", buffering=0) as source:
        info = _extent(source.fileno())
        # A mode change cannot revoke previously opened write handles.
        # Read bounded bytes before validation and never mmap the source.
        if info.st_mode & 0o222:
            raise ValueError("unfinished Conduit page")
        payload = os.pread(source.fileno(), info.st_size, 0)
        if len(payload) != info.st_size:
            raise ValueError("incomplete Conduit page")
        with tempfile.TemporaryFile() as private:
            private.write(payload)
            private.flush()
            return os.dup(private.fileno()), len(payload)


@lru_cache(maxsize=1)
def data_engine():
    return local_library.load("services/conduit", "conduit", DATA_EXPORTS)


@lru_cache(maxsize=1)
def control_engine():
    subprocess.run(["sh", ROOT / "scripts/vesper-source.sh"], cwd=ROOT, check=True)
    return local_library.load("services/control", "control", CONTROL_EXPORTS,
                              ("services/rendezvous", "build/vesper/packages/vesper-chorus"))


class Operation(IntEnum):
    RESIZE = 1
    ATTENTION = 2
    SUSPEND = 3
    RESUME = 4
    PROMPT = 5
    APPROVE = 6
    DECLINE = 7
    CLOSE = 8


def viewport(columns, rows):
    if not (1 <= columns <= 8192 and 1 <= rows <= 8192):
        raise ValueError("invalid viewport")
    return (rows << 16) | columns


class Session:
    def __init__(self, columns=80, rows=24, *, deliver=None):
        self._lock = Lock()
        self._channel = secrets.randbits(64) or 1
        self._state = viewport(columns, rows)
        self._core = control_engine()
        self._deliver = deliver

    @property
    def receipt(self):
        return self._state

    @property
    def sequence(self):
        return self._state >> 40

    @property
    def dimensions(self):
        state = self._state
        return state & 65535, (state >> 16) & 65535

    @property
    def flags(self):
        return self._state >> 32 & 255

    def request(self, op, argument=0, *, number=None):
        with self._lock:
            number = self.sequence + 1 if number is None else number
            if not (0 < number < 1 << 24 and 0 <= argument < 1 << 32):
                raise ValueError("invalid control request")
            message = (number << 40) | (Operation(op) << 32) | argument
            state = self._core.call("exchange", self._channel, self._state, message)
            if not state:
                raise ValueError("control transition denied")
            if self._deliver is not None and self._deliver(message) != state:
                raise ValueError("Conduit peer did not acknowledge the transition")
            self._state = state
            return number

    def __enter__(self):
        return self

    def __exit__(self, *args):
        if self.flags != 8:
            self.request(Operation.CLOSE)


class Legacy:
    """Independent state for one byte producer. No terminal control authority."""

    def __init__(self):
        self._state = 0
        self._core = data_engine()

    def feed(self, raw):
        if len(raw) > MAX_BYTES:
            raise ValueError("oversize legacy chunk")
        output = bytearray(len(raw))
        result = self._core.call("quarantine", raw, output, self._state)
        if result == 2**64-1:
            raise ValueError("bad legacy chunk")
        self._state = result >> 32
        return bytes(output[:result & 0xffffffff])


@dataclass(frozen=True)
class Descriptor:
    kind: int
    rows: int
    schema: int
    size: int

    def encode(self):
        return HEADER.pack(b"NCD1", self.kind, self.schema, self.rows, self.size, 0)


class Table:
    """Column access via the live read-only mapping. Only row indices are sorted."""

    def __init__(self, frame, columns):
        if frame.descriptor.kind != TABLE:
            raise ValueError("not a table")
        self.rows = frame.descriptor.rows
        self._page = frame.data
        count, = struct.unpack_from("<Q", self._page)
        self.columns = struct.unpack_from(f"<{count}Q", self._page, 8)
        if self.columns != tuple(columns):
            raise ValueError("table column identifiers do not match the consumer")
        self._base = 8 + count*8

    def get(self, row, column):
        if not (0 <= row < self.rows and 0 <= column < len(self.columns)):
            raise IndexError("cell outside table")
        tile, lane = divmod(row, 16)
        start = self._base + (tile*len(self.columns)+column)*128
        return struct.unpack_from("<Q", self._page, start+lane*8)[0]

    def order(self, column, descending=False):
        if not 0 <= column < len(self.columns):
            raise IndexError("column outside table")
        return sorted(range(self.rows), key=lambda i: self.get(i, column), reverse=descending)


def tiled(columns, rows):
    columns = tuple(columns)
    count = len(columns)
    if not 1 <= count <= 64 or len(rows) > 131072:
        raise ValueError("invalid table dimensions")
    start = 8 + count*8
    length = start + ((len(rows)+15)//16)*128*count
    if length > MAX_BYTES:
        raise ValueError("split the table into smaller frames")
    buf = bytearray(length)
    struct.pack_into(f"<{count+1}Q", buf, 0, count, *columns)
    for i, row in enumerate(rows):
        if len(row) != count:
            raise ValueError("inconsistent table row")
        tile, lane = divmod(i, 16)
        for j, value in enumerate(row):
            struct.pack_into("<Q", buf, start+(tile*count+j)*128+lane*8, value)
    return bytes(buf)


@dataclass(frozen=True)
class Frame:
    sequence: int
    descriptor: Descriptor
    data: memoryview

    def diagnostics(self):
        if self.descriptor.kind != DIAG:
            raise ValueError("not a diagnostic")
        for code, width, at, undo, _ in struct.iter_unpack("<IIQQQ", self.data):
            yield {"code": code, "start": at, "end": at+width, "undo": undo, "context": "Redacted"}

    def paths(self):
        if self.descriptor.kind != PATHS:
            raise ValueError("not a path tile")
        yield from struct.iter_unpack("<I4B4I", self.data)


class PageWriter:
    """Lend a sealed descriptor to a local or remote offer implementation."""

    def offer(self, header, fd, expected):
        raise NotImplementedError

    def post(self, kind, payload, rows=0, *, schema=None):
        schema = SCHEMA.get(kind) if schema is None else schema
        if schema is None or not isinstance(payload, bytes) or len(payload) > MAX_BYTES:
            raise ValueError("expected a bounded byte payload with a schema")
        header = Descriptor(kind, rows, schema, len(payload)).encode()
        fd = _new_page("conduit")
        try:
            if payload and os.write(fd, payload) != len(payload):
                raise OSError("short Conduit page write")
            _seal_page(fd)
            return self.offer(header, fd, schema)
        finally:
            os.close(fd)

    def produce(self, kind, capacity, write, *, schema=None):
        """Fill one private page. The producer returns (rows, bytes used)."""
        schema = SCHEMA.get(kind) if schema is None else schema
        if (schema is None or type(capacity) is not int or not 0 < capacity <= MAX_BYTES
                or not callable(write)):
            raise ValueError("expected a bounded Conduit producer")
        fd = _new_page("conduit")
        try:
            os.ftruncate(fd, capacity)
            with mmap.mmap(fd, capacity, access=mmap.ACCESS_WRITE) as page:
                rows, size = write(page)
                if (type(size) is not int or not 0 <= size <= capacity or size > len(page)
                        or type(rows) is not int or not 0 <= rows < 1 << 32):
                    raise ValueError("invalid production extent")
            # End the exclusive borrow before truncation and sealing. No
            # mutable mapping survives admission, even if write retained page.
            os.ftruncate(fd, size)
            _seal_page(fd)
            return self.offer(Descriptor(kind, rows, schema, size).encode(), fd, schema)
        finally:
            os.close(fd)


class DataLane(PageWriter):
    """Bounded FIFO of sealed shared page descriptors. One in-order reader."""

    def __init__(self, capacity=16):
        if not 1 <= capacity <= 256:
            raise ValueError("invalid ring size")
        self._ring = [None] * capacity
        self._head = 0
        self._tail = 0
        self._reading = None
        self._closed = False
        self._lock = Lock()
        self._core = data_engine()

    def offer(self, header, fd, expected):
        """The sender retains its file descriptor, even on rejection."""
        if not isinstance(header, bytes) or len(header) != HEADER.size:
            raise ValueError("bad Conduit header size")
        with self._lock:
            if self._closed:
                raise ValueError("Conduit closed")
            if self._tail - self._head == len(self._ring):
                raise BlockingIOError("Conduit ring full")
            handle, size = _take_page(fd)
            try:
                if size:
                    with mmap.mmap(handle, size, access=mmap.ACCESS_READ) as page:
                        kind = self._core.call("inspect", header, page, expected)
                else:
                    kind = self._core.call("inspect", header, b"", expected)
                if not kind:
                    raise ValueError("invalid Conduit frame")
                desc = Descriptor(kind, HEADER.unpack(header)[3], expected, size)
                self._ring[self._tail % len(self._ring)] = (desc, handle)
                self._tail += 1
                return self._tail
            except BaseException:
                os.close(handle)
                raise

    @contextmanager
    def receive(self):
        with self._lock:
            if self._closed:
                raise ValueError("Conduit closed")
            if self._reading or self._head == self._tail:
                raise BlockingIOError("Conduit head unavailable")
            slot = self._head % len(self._ring)
            desc, handle = self._ring[slot]
            page = mmap.mmap(handle, desc.size, access=mmap.ACCESS_READ) if desc.size else b""
            self._reading = Frame(self._head+1, desc, memoryview(page))
        try:
            with self._reading.data:
                yield self._reading
        finally:
            with self._lock:
                self._ring[slot] = None
                self._head += 1
                self._reading = None
                os.close(handle)
            if desc.size:
                page.close()

    @contextmanager
    def retain_table(self, frame):
        """Map the current sealed table independently without copying its payload."""
        with self._lock:
            if self._reading is None or frame is not self._reading or frame.descriptor.kind != TABLE:
                raise ValueError("expected this lane's active table")
            desc, handle = self._ring[self._head % len(self._ring)]
            page = mmap.mmap(handle, desc.size, access=mmap.ACCESS_READ)
        # This mapping owns the file reference after the FIFO slot is reused.
        with page, memoryview(page) as view:
            yield Frame(frame.sequence, desc, view)

    def close(self):
        with self._lock:
            if self._reading:
                raise BlockingIOError("release the current frame first")
            while self._head != self._tail:
                slot = self._head % len(self._ring)
                os.close(self._ring[slot][1])
                self._ring[slot] = None
                self._head += 1
            self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def write_text(lane, payload, target):
    lane.post(TEXT, payload)
    with lane.receive() as frame:
        if frame.descriptor.kind != TEXT:
            raise ValueError("text output received a structured frame")
        target.write(frame.data)
        target.flush()

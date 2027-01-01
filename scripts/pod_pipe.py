"""Persistent Vesh pages. The software Pod owns the single commit point."""
from dataclasses import dataclass, replace
from functools import lru_cache
from struct import Struct

import local_library
from pod import Cut, stop
from pod_storage import digest
from pod_transport import MAX_PAGES, PAGE
from rv64 import ROOT

MAGIC = b"NPIPE001"
HEADER = Struct("<8sQQII20s12s")
CURSOR = Struct("<20Q")
PHASE = ("invalid", "ready", "staged", "closed")
MAX_WINDOW = 8


def check(ok):
    if not ok:
        raise ValueError("invalid or stale Vesh pipe checkpoint")


@lru_cache(maxsize=1)
def engine():
    return local_library.load("pod/pipe", "pipe", {
        "status": ("bytes", "words"),
        "stage": ("bytes", "word_buffer", "u64", "u64", "u64", "u64"),
        "consume": ("bytes", "bytes", "word_buffer"),
    }, ("services/vesh/stream", "prism/literal", "astral/machine", "astral/loader", "astral", "nucleus"))


def revision():
    rev = bytes.fromhex((ROOT/"tools/vesper.rev").read_text().strip())
    check(len(rev) == 20)
    return rev


def extent(length, capacity):
    return (HEADER.size+CURSOR.size+length+PAGE-1)//PAGE*PAGE+capacity*PAGE


@dataclass(frozen=True, repr=False)
class Pipe:
    fabric: int
    group: int
    capacity: int
    note: bytes
    cursor: bytes
    pending: bytes

    def status(self):
        check(type(self.fabric) is int and type(self.group) is int
              and 0 < self.fabric < 1 << 64 and 0 < self.group < 1 << 64)
        check(type(self.capacity) is int and 1 <= self.capacity <= MAX_WINDOW)
        check(type(self.note) is bytes and type(self.cursor) is bytes
              and len(self.cursor) == CURSOR.size and type(self.pending) is bytes)
        check(len(self.pending) == CURSOR.unpack(self.cursor)[18] <= self.capacity*PAGE)
        phase = engine().call("status", self.note, self.cursor)
        check(1 <= phase <= 3)
        return phase

    def encode(self):
        self.status()
        head = HEADER.pack(MAGIC, self.fabric, self.group, self.capacity, len(self.note), revision(), bytes(12))
        size = extent(len(self.note), self.capacity)
        check(size <= PAGE*MAX_PAGES)
        return (head+self.cursor+self.note+self.pending).ljust(size, b"\0")

    @classmethod
    def restore(cls, lease, pages):
        from service_note import MAX_SIZE, decode
        check(type(pages) is bytes and PAGE <= len(pages) <= PAGE*MAX_PAGES)
        version, fabric, group, capacity, length, rev, pad = HEADER.unpack_from(pages)
        check((version, fabric, group, rev, pad) == (MAGIC, lease.fabric, lease.group, revision(), bytes(12)))
        check(1 <= capacity <= MAX_WINDOW and 16 <= length <= MAX_SIZE
              and len(pages) == extent(length, capacity))
        start = HEADER.size+CURSOR.size
        cursor = pages[HEADER.size:start]
        note = pages[start:start+length]
        decode(note)
        remaining = CURSOR.unpack(cursor)[18]
        begin = start+length
        check(remaining <= capacity*PAGE and not any(pages[begin+remaining:]))
        pipe = cls(fabric, group, capacity, note, cursor, pages[begin:begin+remaining])
        pipe.status()
        return pipe

    def stage(self, offset, rows, data, final):
        check(self.status() == 1 and type(data) is bytes and len(data) <= self.capacity*PAGE
              and type(offset) is int and 0 <= offset < 1 << 64
              and type(rows) is int and 0 <= rows < 1 << 64 and type(final) is bool)
        cursor = bytearray(self.cursor)
        check(engine().call("stage", self.note, cursor, offset, rows, len(data), int(final)) == 2)
        return replace(self, cursor=bytes(cursor), pending=data)

    def advance(self):
        check(self.status() == 2)
        cursor = bytearray(self.cursor)
        phase = engine().call("consume", self.note, self.pending[:PAGE], cursor)
        if phase == 0:
            raise ValueError("Vesh rejected the staged page")
        next_pipe = replace(self, cursor=bytes(cursor), pending=self.pending[PAGE:])
        check(next_pipe.status() == phase)
        return next_pipe

    def progress(self):
        phase = self.status()
        words = CURSOR.unpack(self.cursor)
        result = None
        if phase == 3:
            result = {key: words[12+i] for i, key in enumerate(("count", "sum"))
                      if self.note[9] & (1 << i)}
        return dict(phase=PHASE[phase], service=digest(self.note).hex(), offset=words[0],
                    rows=words[16], pages=words[17], queued=words[18], final=bool(words[19]),
                    capacity=self.capacity*PAGE, result=result)


def create(pod, group, owner, source, *, capacity=MAX_WINDOW):
    from guest_service import reduction
    from service_note import encode
    pod._admin()
    note = encode(reduction(source))
    empty = Pipe(pod.fabric, group, capacity, note, bytes(CURSOR.size), b"")
    return pod.create(group, owner, empty.encode())


def load(pod, lease):
    return Pipe.restore(lease, pod.load(lease))


def stage(pod, lease, offset, rows, data, *, final=False):
    staged = load(pod, lease).stage(offset, rows, data, final)
    return pod.save(lease, staged.encode())


def advance(pod, lease, *, cut=Cut.NONE):
    check(isinstance(cut, Cut) and cut in (Cut.NONE, Cut.BEFORE_PERSIST, Cut.LOST_REPLY))
    successor = load(pod, lease).advance().encode()
    stop(cut, Cut.BEFORE_PERSIST)
    # The old lease remains valid until this update commits both the
    # shortened input tail and the successor's scanner and aggregates.
    updated = pod.save(lease, successor)
    stop(cut, Cut.LOST_REPLY)
    return updated

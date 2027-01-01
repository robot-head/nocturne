"""Typed payloads for the Vesper workspace event graph and its ordered visible view."""
from dataclasses import dataclass
from functools import lru_cache
import secrets
import struct

from blake3 import blake3

import local_library


LIMIT = 1 << 20
MAX = (1 << 64)-1
CAPACITY = 64 << 20
HEADER = struct.Struct("<4s8s16sI")
EVENT = struct.Struct("<5Q")
LENGTH = struct.Struct("<I")
INDEX = struct.Struct("<Q")
RIGHT, DELETE = 2, 3
ROOT = (0, 0)


@lru_cache(maxsize=1)
def engine():
    return local_library.load("services/workspace", "workspace", {
        "merge": ("words", "words", "word_buffer"),
        "render": ("words", "word_buffer", "word_buffer", "u64"),
    })


def identity():
    return secrets.randbits(64) or 1


@dataclass(frozen=True, slots=True, repr=False)
class Event:
    key: tuple
    parent: tuple
    side: int
    data: bytes

    def header(self):
        return EVENT.pack(*self.key, *self.parent, self.side)


def recipe(commands, size, position=MAX):
    arena = bytearray(64*(size+1))
    result = bytearray(8*(size+1))
    count = engine().call("render", commands, arena, result, position)
    if not 1 <= count <= size+1:
        raise ValueError("invalid event graph or insertion point")
    hint, = INDEX.unpack_from(result)
    if hint >> 2 > size or hint & 3 not in (1, 2):
        raise ValueError("invalid event anchor")
    return hint, tuple(i-1 for i, in INDEX.iter_unpack(memoryview(result)[8:count*8]))


def text_atom(data):
    if len(data.decode("utf-8")) != 1:
        raise ValueError("expected exactly one Unicode scalar")


class Workspace:
    """Each instance has one local actor. Bytes on the wire never select that actor."""
    def __init__(self, *, domain=b"TEXT", document=None, actor=None, validate=text_atom):
        self.domain = domain
        self.document = secrets.token_bytes(16) if document is None else document
        self.actor = identity() if actor is None else actor
        if (not 0 < self.actor <= MAX or len(self.document) != 16 or
                not 1 <= len(domain) <= 8 or b"\0" in domain):
            raise ValueError("invalid workspace identity")
        self.validate = validate
        self._events, self._packet, self._view, self._size = (), b"", (), HEADER.size+32
        self._append = 2

    @property
    def frontier(self):
        return self._events[-1].key[0] if self._events else 0

    @property
    def event_count(self):
        return len(self._events)

    def __len__(self):
        return len(self._view)

    def values(self):
        for index in self._view:
            yield self._events[index].data

    def text(self):
        return b"".join(self.values()).decode("utf-8")

    def _publish(self, events):
        if len(events) > LIMIT:
            raise ValueError("event budget exceeded")
        size = HEADER.size+32
        for op in events:
            size += EVENT.size+LENGTH.size+len(op.data)
            if size > CAPACITY or len(op.data) > 65536 or not isinstance(op.data, bytes):
                raise ValueError("payload budget exceeded")
            if op.side == DELETE:
                if op.data:
                    raise ValueError("unexpected deletion payload")
            else:
                self.validate(op.data)
        packet = b"".join(op.header() for op in events)
        append, view = recipe(packet, len(events))
        if any(i < 0 or i >= len(events) for i in view):
            raise ValueError("invalid view index")
        self._events, self._packet = tuple(events), packet
        self._view, self._append, self._size = view, append, size

    def edit(self, position, removed, atoms):
        """Replace a single visible interval atomically, retaining concurrent children."""
        if not 0 <= position <= len(self) or not 0 <= removed <= len(self)-position:
            raise ValueError("invalid edit interval")
        hint = self._append
        if position != len(self):
            hint, _ = recipe(self._packet, self.event_count, position)
        anchor = hint >> 2
        parent = self._events[anchor-1].key if anchor else ROOT
        side = hint & 3
        events = list(self._events)
        clock = self.frontier

        def append(target, tag, data):
            nonlocal clock
            if clock == MAX or len(events) >= LIMIT:
                raise ValueError("workspace needs a checkpoint")
            clock += 1
            key = (clock, self.actor)
            events.append(Event(key, target, tag, data))
            return key

        for i in self._view[position:position+removed]:
            append(self._events[i].key, DELETE, b"")
        for atom in atoms:
            parent = append(parent, side, atom)
            side = RIGHT
        if len(events) != self.event_count:
            self._publish(events)

    def replace(self, start, stop, text):
        self.edit(start, stop-start, (scalar.encode() for scalar in text))

    def fork(self, actor=None):
        peer = Workspace(domain=self.domain, document=self.document, actor=actor, validate=self.validate)
        peer._events, peer._packet, peer._view = self._events, self._packet, self._view
        peer._append, peer._size = self._append, self._size
        return peer

    def merge(self, peer):
        if self.document != peer.document or self.domain != peer.domain:
            raise ValueError("workspace domain mismatch")
        n = min(LIMIT, self.event_count+peer.event_count)
        out = bytearray(n*8)
        count = engine().call("merge", self._packet, peer._packet, out)
        if not 1 <= count <= n+1:
            raise ValueError("rejected event union")
        left = right = 0
        union = []
        for word, in INDEX.iter_unpack(memoryview(out)[:(count-1)*8]):
            op = word & 3
            if op == 3 and self._events[left] != peer._events[right]:
                raise ValueError("two payloads for the same event")
            if not op or word >> 2 != (left if op & 1 else right):
                raise ValueError("malformed merge recipe")
            union.append(self._events[left] if op & 1 else peer._events[right])
            left += op & 1
            right += op >> 1
        if (left, right) != (self.event_count, peer.event_count):
            raise ValueError("incomplete merge recipe")
        if len(union) != self.event_count:
            self._publish(union)

    def encode(self):
        out = bytearray(HEADER.pack(b"NWD1", self.domain, self.document, self.event_count))
        for op in self._events:
            out += op.header()+LENGTH.pack(len(op.data))+op.data
        out += blake3(out).digest()
        return bytes(out)

    @classmethod
    def decode(cls, raw, *, domain=b"TEXT", actor=None, validate=text_atom):
        if not HEADER.size+32 <= len(raw) <= CAPACITY:
            raise ValueError("invalid workspace size")
        magic, kind, doc, count = HEADER.unpack_from(raw)
        if (magic != b"NWD1" or kind.rstrip(b"\0") != domain or count > LIMIT or
                blake3(memoryview(raw)[:-32]).digest() != raw[-32:]):
            raise ValueError("corrupt workspace envelope")
        result = cls(domain=domain, document=doc, actor=actor, validate=validate)
        start, stop = HEADER.size, len(raw)-32
        events = []
        for _ in range(count):
            if start+EVENT.size+LENGTH.size > stop:
                raise ValueError("short event packet")
            t, a, pt, pa, side = EVENT.unpack_from(raw, start)
            length, = LENGTH.unpack_from(raw, start+EVENT.size)
            start += EVENT.size+LENGTH.size
            if length > 65536 or length > stop-start:
                raise ValueError("bad event length")
            events.append(Event((t, a), (pt, pa), side, bytes(raw[start:start+length])))
            start += length
        if start != stop:
            raise ValueError("workspace trailing data")
        result._publish(events)
        return result

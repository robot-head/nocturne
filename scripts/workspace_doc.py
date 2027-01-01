"""Local-first workspace documents. The wire format carries edits, never authority."""
from dataclasses import dataclass
import secrets
import struct

from blake3 import blake3

from event_graph import Dot, Edit, EVENTS, FAN_IN, MAX_BYTES, natural, plan, replay, splice, valid

MAGIC = b"NWDOC\x01\r\n"
HEADER = struct.Struct("<8s16sQ32sII")
EDIT = struct.Struct("<5Q2I")
PARENT = struct.Struct("<QQ")
LIMIT = 64 << 20


def actor_id():
    return secrets.randbits(64) or 1


@dataclass(frozen=True, slots=True)
class Base:
    identity: bytes
    epoch: int
    predecessor: bytes
    text: str

    def __post_init__(self):
        valid(type(self.identity) is bytes and len(self.identity) == 16 and any(self.identity))
        valid(natural(self.epoch) and type(self.predecessor) is bytes and len(self.predecessor) == 32)
        valid((self.epoch == 0) == (self.predecessor == bytes(32)))
        valid(type(self.text) is str and len(self.text.encode()) <= MAX_BYTES)


def encode(base, edits):
    text = base.text.encode()
    wire = bytearray(HEADER.pack(MAGIC, base.identity, base.epoch, base.predecessor, len(text), len(edits)))
    wire.extend(text)
    for op in edits:
        value = op.text.encode()
        wire.extend(EDIT.pack(op.dot.actor, op.dot.number, op.time, op.at, op.erase,
                              len(op.parents), len(value)))
        for ref in op.parents:
            wire.extend(PARENT.pack(ref.actor, ref.number))
        wire.extend(value)
        valid(len(wire) <= LIMIT)
    return bytes(wire)


def decode(payload):
    valid(isinstance(payload, (bytes, bytearray, memoryview)) and len(payload) <= LIMIT)
    data = bytes(payload)
    offset = 0

    def take(n):
        nonlocal offset
        valid(0 <= n <= len(data)-offset, "truncated workspace document")
        start, offset = offset, offset+n
        return data[start:offset]

    magic, identity, epoch, prior, size, count = HEADER.unpack(take(HEADER.size))
    valid(magic == MAGIC and size <= MAX_BYTES and count <= EVENTS)
    base = Base(identity, epoch, prior, take(size).decode())
    history = []
    for _ in range(count):
        actor, number, tick, at, erase, width, n = EDIT.unpack(take(EDIT.size))
        valid(width <= FAN_IN and n <= MAX_BYTES)
        parents = tuple(Dot(*PARENT.unpack(take(PARENT.size))) for _ in range(width))
        op = Edit(Dot(actor, number), tick, parents, at, erase, take(n).decode())
        valid(not history or history[-1].key < op.key, "events out of order")
        history.append(op)
    valid(offset == len(data), "trailing document bytes")
    return base, tuple(history)


class Document:
    """One writer. Fork a different actor before editing on another device."""

    def __init__(self, text="", *, actor=None, identity=None):
        self.actor = actor_id() if actor is None else actor
        valid(natural(self.actor, start=1))
        self._base = Base(secrets.token_bytes(16) if identity is None else identity, 0, bytes(32), text)
        self._events = {}
        self._heads = ()
        self._number = self._clock = 0
        self._revision = 1
        self._text, self._size = text, len(text.encode())

    @property
    def identity(self):
        return self._base.identity

    @property
    def epoch(self):
        return self._base.epoch

    @property
    def frontier(self):
        return self._heads

    @property
    def clock(self):
        return self._clock

    @property
    def text(self):
        return self._text

    @property
    def revision(self):
        # Local incarnation for seat transfers. Even a content-preserving
        # merge retires an outstanding offer from this replica.
        return self._revision

    def same_text(self, peer):
        """Content equivalence confers no permission to replace a causal log."""
        from document_content import same
        if not isinstance(peer, Document):
            return False
        return same(self.text.encode(), peer.text.encode())

    def fork(self, *, actor=None):
        peer = Document(self._base.text, actor=actor, identity=self.identity)
        valid(peer.actor != self.actor, "replicas require separate writer IDs")
        peer._base = self._base
        peer._events = self._events.copy()
        peer._heads = self._heads
        peer._clock = self._clock
        peer._number = self._counter(peer.actor)
        peer._text, peer._size = self._text, self._size
        return peer

    def _counter(self, actor):
        return max((d.number for d in self._events if d.actor == actor), default=0)

    def edit(self, at, erase, text):
        op = Edit(Dot(self.actor, self._number+1), self._clock+1, self._heads, at, erase, text)
        size = self._size+len(text.encode())
        valid(size <= MAX_BYTES and len(self._events) < EVENTS, "checkpoint required")
        result = splice(self._text, op)
        self._events[op.dot] = op
        self._heads = (op.dot,)
        self._number, self._clock = op.dot.number, op.time
        self._text, self._size = result, size
        self._revision += 1
        return op

    def _union(self, base, edits):
        valid(base == self._base, "unrelated document or checkpoint")
        merged = self._events.copy()
        for op in edits:
            valid(merged.setdefault(op.dot, op) == op, "conflicting edit identity")
        if len(merged) == len(self._events):
            return False
        graph = plan(base.text, merged.values())
        result = replay(base.text, graph)
        self._events, self._heads = merged, graph.frontier
        self._number, self._clock = self._counter(self.actor), graph.edits[-1].time
        self._text, self._size = result, graph.size
        self._revision += 1
        return True

    def merge(self, peer):
        valid(isinstance(peer, Document))
        return self._union(peer._base, peer._events.values())

    def export(self):
        return encode(self._base, sorted(self._events.values(), key=lambda v: v.key))

    def receive(self, payload):
        base, edits = decode(payload)
        # A packet describes a self-contained past. Missing dependencies
        # must be rejected even when already resident on this replica.
        plan(base.text, edits)
        return self._union(base, edits)

    @classmethod
    def restore(cls, payload, *, actor=None):
        base, edits = decode(payload)
        doc = cls(base.text, identity=base.identity, actor=actor)
        doc._base = base
        doc._union(base, edits)
        return doc

    def snapshot(self, frontier):
        """Project a named causal cut without changing the current document."""
        remaining, selected = list(frontier), {}
        while remaining:
            dot = remaining.pop()
            valid(dot in self._events, "unknown edit")
            if dot not in selected:
                op = self._events[dot]
                selected[dot] = op
                remaining.extend(op.parents)
        return replay(self._base.text, plan(self._base.text, selected.values()))

    def acknowledgement(self):
        return self.actor, blake3(self.export()).digest()

    def compact(self, members, acknowledgements):
        """Barrier over the caller's explicit cohort. Reject old epochs on rejoin."""
        cohort = set(members)
        valid(self.actor in cohort and all(natural(i, start=1) for i in cohort))
        _, digest = self.acknowledgement()
        for actor, root in acknowledgements:
            valid(actor in cohort and root == digest, "missing or stale checkpoint agreement")
            cohort.remove(actor)
        valid(not cohort, "missing checkpoint agreement")
        self._base = Base(self.identity, self.epoch+1, digest, self.text)
        self._events.clear()
        self._heads = ()
        self._number = self._clock = 0
        self._size = len(self.text.encode())
        self._revision += 1

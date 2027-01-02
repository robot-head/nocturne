"""Vesper is the single authority for pod ownership and window retirement."""
from dataclasses import astuple, dataclass
from enum import IntEnum
from functools import lru_cache
from struct import Struct

import local_library


STATE = Struct("<16Q")
EVENT = Struct("<11Q")
DURABLE, RETIRED = 4, 2


class Window(IntEnum):
    TYPE2 = 1
    HDM = 2


class Op(IntEnum):
    MOVE = 1
    COPY = 2
    REVOKE = 3
    SAVE = 4
    PERSIST = 5
    INVALIDATE = 6
    DRAIN = 7
    HART = 8
    FINISH = 9


class Rejected(ValueError):
    pass


@lru_cache(maxsize=1)
def engine():
    return local_library.load("pod/ledger", "podledger", {
        "validate": ("words",), "reserve": ("u64", "u64"),
        "repairs": ("words",), "horizon": ("u64", "u64", "u64"),
        "step": ("words", "words", "word_buffer"),
    }, ("nucleus",))


@lru_cache(maxsize=1)
def clock():
    return local_library.load("pod/clock", "podclock", {
        "horizon": ("u64", "u64", "u64"),
    }, ("services/reconcile",))


def horizon(generation, repairs, ticks):
    if type(ticks) is not int or not 0 <= ticks <= 65536:
        raise Rejected("expected 0 to 65536 ticks")
    bound = engine().call("horizon", generation, repairs, ticks)
    if bound > min(repairs, ticks):
        raise Rejected("repair plan exceeds the durable epoch range")
    spent = clock().call("horizon", generation, repairs, ticks)
    if spent != bound:
        raise Rejected("repair clock disagrees with the durable ledger")
    return spent


def encoded(schema, fields):
    if any(type(n) is not int or not 0 <= n < 1 << 64 for n in fields):
        raise Rejected("invalid unsigned coordination field")
    return schema.pack(*fields)


@dataclass(frozen=True, slots=True)
class Lease:
    fabric: int
    group: int
    owner: int
    epoch: int

    def __post_init__(self):
        encoded(Struct("<4Q"), astuple(self))


@dataclass(frozen=True, slots=True)
class Group:
    fabric: int
    group: int
    nodes: int
    owner: int
    epoch: int
    sequence: int
    image: int
    replica: int
    action: int
    peer: int
    phase: int
    kind: int
    key: int
    waiting: int
    mask: int
    pages: int

    @classmethod
    def new(cls, fabric, group, nodes, owner, pages):
        if not owner:
            raise Rejected("expected an initial owner")
        record = cls(fabric, group, nodes, owner, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, pages)
        return cls.load(record.encode())

    @classmethod
    def load(cls, data):
        if (type(data) is not bytes or len(data) != STATE.size
                or engine().call("validate", data) != 1):
            raise Rejected("invalid coordination record")
        return cls(*STATE.unpack(data))

    def encode(self):
        return encoded(STATE, astuple(self))

    def repairs(self):
        count = engine().call("repairs", self.encode())
        if count > 5:
            raise Rejected("invalid retirement state")
        return count

    def lease(self):
        if self.action or not self.owner:
            raise PermissionError("execution is suspended or revoked")
        return Lease(self.fabric, self.group, self.owner, self.epoch)

    def request(self, op, *, peer=0, kind=None, key=0, extra=0):
        if not isinstance(op, Op):
            raise Rejected("invalid coordination operation")
        through = 0
        if self.action:
            if (peer, kind, key) != (0, None, 0):
                raise Rejected("unexpected second window")
            peer, kind, key, through = self.peer, self.kind, self.key, self.sequence
        else:
            if kind is not None and not isinstance(kind, Window):
                raise Rejected("invalid window kind")
            kind = 0 if kind is None else int(kind)
        return encoded(EVENT, (int(op), self.fabric, self.group, self.owner,
                               self.epoch, self.sequence, peer, kind, key, through, extra))

    def apply(self, packet):
        result = bytearray(STATE.size)
        if (type(packet) is not bytes or len(packet) != EVENT.size
                or engine().call("step", self.encode(), packet, result) != 1):
            raise Rejected("coordination transition denied")
        return Group(*STATE.unpack(result))

    def step(self, op, **kw):
        return self.apply(self.request(op, **kw))

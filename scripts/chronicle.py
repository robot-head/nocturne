"""Chronicle recording, exact effect replay and reversible debug frames.

There is a single writer per log. Clients supply the source and the expected
root independently when opening a recording. No program code is serialized.
"""
from dataclasses import dataclass
from enum import IntEnum
from functools import lru_cache
from struct import Struct
from threading import get_ident

from blake3 import blake3

import local_library

HEADER = Struct("<4sI32s")
WIRE = Struct("<QHHI")
PAYLOAD = Struct("<III")
INDEX = Struct("<QQ")
ADDRESS = Struct("<I")
PEER = Struct("<H")
GRANT = Struct("<QQQ")
HANDLE = Struct("<Q")
MAX_TICKS = 65536
MAX_BYTES = 32 << 20
MAX_FIELD = 1 << 20
SPACE = 1 << 32
MAGIC = b"NCR1"


class Op(IntEnum):
    SYSCALL = 1
    MMIO = 2
    TIMER = 3
    DMA = 4
    MESSAGE = 5
    CXL = 6
    GRANT = 7
    REVOKE = 8
    WRITE = 9
    ASSERT = 10


class Diverged(ValueError):
    def __init__(self, tick):
        super().__init__(f"execution diverged at effect {tick}")
        self.tick = tick


def require(ok):
    if not ok:
        raise ValueError("invalid Chronicle event")


def revision(data):
    require(type(data) is bytes and len(data) <= MAX_FIELD)
    return blake3(data).digest()


@lru_cache(maxsize=1)
def reader():
    return local_library.load("atelier/chronicle", "chronicle", {"index": ("bytes", "word_buffer")})


@dataclass(frozen=True, slots=True)
class Event:
    tick: int
    op: Op
    capsule: int
    site: int
    request: bytes
    reply: bytes

    def fields(self):
        return PAYLOAD.pack(self.site, len(self.request), len(self.reply))+self.request+self.reply

    def receipt(self, data):
        return WIRE.pack(self.tick, self.op, self.capsule, int.from_bytes(blake3(data).digest(4), "little"))

    def check_reply(self):
        if self.op in (Op.GRANT, Op.REVOKE, Op.WRITE, Op.ASSERT):
            require(not self.reply)
        write = self.write()
        if write:
            require(write[0]+len(write[1]) <= SPACE)

    def write(self):
        if self.op == Op.DMA:
            return ADDRESS.unpack_from(self.request)[0], self.reply
        if self.op == Op.WRITE:
            return ADDRESS.unpack_from(self.request)[0], memoryview(self.request)[ADDRESS.size:]
        return None


def validate(op, capsule, site, request):
    require(isinstance(op, Op) and type(capsule) is int and 0 < capsule <= 65535)
    require(type(site) is int and 0 <= site <= MAX_FIELD)
    require(type(request) is bytes and len(request) <= MAX_FIELD)
    if op in (Op.CXL, Op.MESSAGE):
        require(len(request) >= PEER.size and PEER.unpack_from(request)[0] not in (0, capsule))
    if op in (Op.DMA, Op.WRITE):
        require(len(request) >= ADDRESS.size)
    if op == Op.GRANT:
        require(len(request) == GRANT.size)
    if op == Op.REVOKE:
        require(len(request) == HANDLE.size)
    if op == Op.ASSERT:
        require(request[:1] in (b"\0", b"\1"))


class Lineage:
    """Debugger metadata only. Recorded integers never become live handles."""
    def __init__(self):
        self.grants = {}
        self.revoked = set()

    def path(self, handle):
        path = []
        while handle:
            require(handle in self.grants and handle not in self.revoked and len(path) < 64)
            path.append(handle)
            handle = self.grants[handle][1]
        return tuple(path)

    def add(self, event):
        if event.op == Op.GRANT:
            handle, parent, mask = GRANT.unpack(event.request)
            require(handle and handle not in self.grants and mask)
            if parent:
                require(len(self.path(parent)) < 64 and not mask & ~self.grants[parent][2])
            self.grants[handle] = (event.capsule, parent, mask)
        if event.op == Op.REVOKE:
            handle, = HANDLE.unpack(event.request)
            require(self.path(handle) and self.grants[handle][0] == event.capsule)
            self.revoked.add(handle)

    def undo(self, event):
        if event.op == Op.GRANT:
            del self.grants[HANDLE.unpack_from(event.request)[0]]
        if event.op == Op.REVOKE:
            self.revoked.remove(HANDLE.unpack(event.request)[0])


class Record:
    """Call handlers exactly once while recording. A failed invocation aborts publication."""
    def __init__(self, source):
        self.source = revision(source)
        self.limit = len(source)
        self.thread = get_ident()
        self.count = 0
        self.receipts = bytearray()
        self.payload = bytearray()
        self.lineage = Lineage()
        self.busy = False

    def call(self, op, capsule, site, request, handler):
        require(get_ident() == self.thread and not self.busy and self.count < MAX_TICKS)
        validate(op, capsule, site, request)
        require(site <= self.limit)
        self.busy = True
        reply = handler()
        require(type(reply) is bytes and len(reply) <= MAX_FIELD)
        event = Event(self.count+1, op, capsule, site, request, reply)
        packet = event.fields()
        total = len(self.payload)+len(packet)+HEADER.size+WIRE.size*event.tick
        require(total <= MAX_BYTES)
        self.lineage.add(event)
        event.check_reply()
        self.receipts.extend(event.receipt(packet))
        self.payload.extend(packet)
        self.count += 1
        self.busy = False
        return reply

    def seal(self):
        require(get_ident() == self.thread and not self.busy and self.count)
        self.busy = True
        data = HEADER.pack(MAGIC, self.count, self.source)+self.receipts+self.payload
        return data, blake3(data).digest()


@dataclass(frozen=True, slots=True)
class Trace:
    source: bytes
    root: bytes
    events: tuple[Event, ...]

    @classmethod
    def load(cls, source, data, root):
        require(type(data) is bytes and HEADER.size <= len(data) <= MAX_BYTES)
        require(type(root) is bytes and root == blake3(data).digest())
        tag, count, digest = HEADER.unpack_from(data)
        require(tag == MAGIC and digest == revision(source) and 0 < count <= MAX_TICKS)
        position = HEADER.size+WIRE.size*count
        require(position+count*PAYLOAD.size <= len(data))
        receipts = data[HEADER.size:position]
        index = bytearray(count*INDEX.size)
        require(reader().call("index", receipts, index) == count)
        history = Lineage()
        result = []
        for i, (key, identity) in enumerate(INDEX.iter_unpack(index)):
            tick, op, capsule = key >> 16, Op(key & 65535), identity >> 32
            require(tick == i+1 and position+PAYLOAD.size <= len(data))
            site, a, b = PAYLOAD.unpack_from(data, position)
            start, position = position, position+PAYLOAD.size
            require(max(a, b) <= MAX_FIELD and position+a+b <= len(data) and site <= len(source))
            request, reply = data[position:position+a], data[position+a:position+a+b]
            position += a+b
            validate(op, capsule, site, request)
            event = Event(tick, op, capsule, site, request, reply)
            require(event.receipt(data[start:position]) == receipts[WIRE.size*i:WIRE.size*(i+1)])
            require(identity & 0xffffffff == WIRE.unpack_from(receipts, WIRE.size*i)[3])
            event.check_reply()
            history.add(event)
            result.append(event)
        require(position == len(data))
        return cls(digest, root, tuple(result))

    def assertions(self):
        return tuple(e for e in self.events if e.op == Op.ASSERT and not e.request[0])


class Replay:
    """Consume exactly the original boundary calls. Never invoke a host handler."""
    def __init__(self, trace):
        self.trace, self.tick, self.failed = trace, 0, False

    def call(self, op, capsule, site, request, handler=None):
        validate(op, capsule, site, request)
        if not self.failed and self.tick < len(self.trace.events):
            event = self.trace.events[self.tick]
            if (op, capsule, site, request) == (event.op, event.capsule, event.site, event.request):
                self.tick += 1
                return event.reply
        self.failed = True
        raise Diverged(self.tick+1)

    def finish(self):
        if self.failed or self.tick != len(self.trace.events):
            raise Diverged(self.tick+1)


@dataclass(frozen=True, slots=True)
class DebugFrame:
    tick: int
    capsule: int
    event: Event | None
    address: int
    memory: bytes
    lineage: tuple[int, ...]
    peer: int | None


class Cursor:
    """Walk either way by applying or undoing one boundary at a time.

    The debug space starts zeroed. Only writes and DMA completions populate
    it. Keep sparse write histories so jumping between distant guest offsets
    cannot allocate the intervening address space.
    """
    def __init__(self, trace):
        self.trace, self.tick = trace, 0
        self.memory, self.peers = {}, {}
        self.capabilities = Lineage()

    def move(self, target):
        require(type(target) is int and 0 <= target <= len(self.trace.events))
        while self.tick != target:
            forward = self.tick < target
            event = self.trace.events[self.tick if forward else self.tick-1]
            if forward:
                self.capabilities.add(event)
            else:
                self.capabilities.undo(event)
            channel = None
            if event.op in (Op.DMA, Op.WRITE):
                channel = self.memory
            if event.op in (Op.CXL, Op.MESSAGE):
                channel = self.peers
            if channel is not None:
                if forward:
                    channel.setdefault(event.capsule, []).append(event)
                else:
                    require(channel[event.capsule].pop() == event)
            self.tick += 1 if forward else -1
        return self

    def frame(self, capsule, address=0, length=0, handle=0):
        require(type(capsule) is int and 0 < capsule <= 65535)
        require(type(handle) is int and handle >= 0)
        require(type(address) is int and type(length) is int)
        require(0 <= address <= SPACE-length and 0 <= length <= MAX_FIELD)
        result = bytearray(length)
        for record in self.memory.get(capsule, ()):
            start, data = record.write()
            lo, hi = max(start, address), min(start+len(data), address+length)
            if lo < hi:
                result[lo-address:hi-address] = data[lo-start:hi-start]
        last = self.trace.events[self.tick-1] if self.tick else None
        peers = self.peers.get(capsule)
        peer = PEER.unpack_from(peers[-1].request)[0] if peers else None
        path = self.capabilities.path(handle)
        if path:
            require(self.capabilities.grants[handle][0] == capsule)
        return DebugFrame(self.tick, capsule, last, address, bytes(result), path, peer)

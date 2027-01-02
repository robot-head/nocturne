"""Hosted boundary for an ASC mailbox and ordered DART map/drain replies."""
from dataclasses import dataclass
from enum import IntEnum
from functools import lru_cache
from struct import Struct, pack

import local_library
import rendezvous

ASC = Struct("<QQ")
WAKE = (6 << 52) | 0x220
REGION = 3 << 20


class Event(IntEnum):
    RX = 1
    NEXT = 2
    MAPPED = 3
    STOP = 4
    TIMEOUT = 5
    RESET_DONE = 6
    FENCE_DONE = 7


class Kind(IntEnum):
    RESET = 0
    SEND = 1
    WAIT = 2
    MAP = 3
    READY = 4
    APPLICATION = 5
    INVALIDATE = 6
    RETIRED = 7
    REJECT = 8


@lru_cache(maxsize=1)
def engine():
    return local_library.load("drivers/rtkit", "asc", {
        "begin": ("word_buffer", "words", "buffer"),
        "step": ("word_buffer", "u64", "u64", "bytes", "buffer"),
        "receipt": ("bytes",),
    })


def word(n):
    if type(n) is not int or not 0 <= n < 1 << 64:
        raise ValueError("expected a mailbox word")
    return n


@dataclass(frozen=True)
class Action:
    kind: Kind
    low: int = 0
    high: int = 0


class Mailbox:
    """Single writer. Only RX originates from the device."""
    def __init__(self):
        self._state = bytearray(32*8)
        self.epoch = self.stream = self.base = self.ready = 0
        self.endpoints = 0
        self.profile = rendezvous.Protocol.RTKIT
        self._drain = None

    def start(self, epoch, stream, base, endpoint=0, *, companion=None):
        grant = pack("<5Q", word(epoch), word(stream), word(base), REGION, word(endpoint))
        if companion is not None:
            grant += pack("<Q", word(companion))
        output = bytearray(ASC.size)
        result = Kind(engine().call("begin", self._state, grant, output))
        if result != Kind.SEND or ASC.unpack(output) != (WAKE, 0):
            raise ValueError("invalid RTKit grant or outstanding session")
        self.epoch, self.stream, self.base, self.ready = epoch, stream, base, 0
        self.endpoints = endpoint | ((companion or 0) << 8)
        self.profile = {0x21: rendezvous.Protocol.AGX, 0x23: rendezvous.Protocol.DCP,
                        0x37: rendezvous.Protocol.DCP}.get(companion, rendezvous.Protocol.RTKIT)
        return Action(result, WAKE, 0)

    def start_ans(self, bundle, handoff, epoch, base, endpoint=0):
        # Authenticate independently measured carveouts before issuing power.
        record, = (row for row in bundle.attest(handoff) if row["role"] == "ans")
        rendezvous.project(rendezvous.Protocol.RTKIT)
        return self.start(epoch, record["stream"], base, endpoint)

    def start_graphics(self, bundle, handoff, role, epoch, base, *, framebuffer=False):
        if role not in ("agx", "dcp") or (framebuffer and role != "dcp"):
            raise ValueError("unsupported graphics endpoint")
        record, = (row for row in bundle.attest(handoff) if row["role"] == role)
        companion = 0x21 if role == "agx" else 0x37 if framebuffer else 0x23
        rendezvous.project(rendezvous.Protocol.AGX if role == "agx" else rendezvous.Protocol.DCP)
        return self.start(epoch, record["stream"], base, 0x20, companion=companion)

    def recover(self, adapter):
        """Recover a failed endpoint only after reset and acknowledged invalidation."""
        if self._drain == Kind.INVALIDATE:
            return self._invalidate(adapter)
        if self._drain != Kind.RESET:
            return Action(Kind.REJECT)
        proof = adapter.reset(self.stream, self.epoch, self.base)
        if type(proof) is not tuple or len(proof) != 3:
            return Action(Kind.REJECT)
        epoch, stream, base = proof
        result = self.step(Event.RESET_DONE, stream, base, epoch=epoch)
        if result.kind != Kind.INVALIDATE:
            return result
        return self._invalidate(adapter)

    def _invalidate(self, adapter):
        proof = adapter.invalidate(self.stream, self.epoch, self.base, REGION)
        if type(proof) is not tuple or len(proof) != 3:
            return Action(Kind.REJECT)
        epoch, stream, base = proof
        return self.step(Event.FENCE_DONE, stream, base, epoch=epoch)

    def step(self, event, low=0, high=0, *, epoch=None):
        if not isinstance(event, Event):
            raise ValueError("unknown RTKit event")
        epoch = self.epoch if epoch is None else word(epoch)
        output = bytearray(ASC.size)
        kind = Kind(engine().call("step", self._state, epoch, int(event),
                                  ASC.pack(word(low), word(high)), output))
        a, b = ASC.unpack(output)
        if kind in (Kind.RESET, Kind.INVALIDATE):
            self._drain = kind
        if kind == Kind.RETIRED:
            self._drain = None
        if kind == Kind.READY:
            seal = engine().call("receipt", bytes(output[:8]))
            if not seal or seal != a or b != epoch or (seal >> 48) != self.endpoints:
                raise ValueError("bad RTKit power receipt")
            self.ready = rendezvous.complete(self.profile, epoch, WAKE, WAKE, seal)
        if kind == Kind.RESET or (event == Event.STOP and kind == Kind.SEND):
            self.ready = 0
        return Action(kind, a, b)

    def pump(self, adapter, *, stop=False, budget=256):
        """Advance until ready, an application event, or a fenced shutdown.

        An adapter must complete actual work before acknowledging it.
        A short budget leaves the caller responsible for reset and drain.
        """
        if type(budget) is not int or not 1 <= budget <= 4096:
            raise ValueError("invalid RTKit step budget")
        result = self.step(Event.STOP if stop else Event.NEXT)
        for _ in range(budget):
            if result.kind == Kind.SEND:
                adapter.send(result.low, result.high)
                result = self.step(Event.NEXT)
            elif result.kind == Kind.WAIT:
                record = adapter.receive()
                if record is None:
                    return self.step(Event.TIMEOUT)
                result = self.step(Event.RX, *record)
            elif result.kind == Kind.MAP:
                epoch, addr, size = adapter.map_zeroed(self.stream, self.epoch, result.low, result.high)
                result = self.step(Event.MAPPED, addr, size, epoch=epoch)
            elif result.kind == Kind.INVALIDATE:
                return self._invalidate(adapter)
            else:
                return result
        if result.kind in (Kind.READY, Kind.APPLICATION, Kind.REJECT, Kind.RESET):
            return result
        if result.kind == Kind.INVALIDATE:
            return self._invalidate(adapter)
        return self.step(Event.TIMEOUT)

"""Ordered board interface for Apple application endpoints and DART loans."""
from dataclasses import dataclass
from functools import lru_cache
from struct import pack, unpack

from astral_firmware import Bundle
import local_library
from rtkit import ASC, Event, Kind, Mailbox, word

PAGE = 16384
READY, POST, POLL, UNMAP, RESUME, RESET, REAP = range(1, 8)
FLAG, TIMEOUT, RESET_DONE, FENCED = range(1, 5)


@lru_cache(maxsize=1)
def engine():
    return local_library.load("drivers/apple_agx_dcp", "apple_gpu", {
        "compute": ("word_buffer", "words", "bytes"),
        "dispatch": ("word_buffer", "words", "bytes", "buffer", "word_buffer"),
        "event": ("word_buffer", "words", "bytes"),
        "event_head": ("words",),
    }, ("drivers/rtkit",))


def words(*args):
    return pack(f"<{len(args)}Q", *(word(n) for n in args))


def snapshot(raw, size):
    if type(raw) not in (bytes, bytearray) or len(raw) != size:
        raise OSError("invalid Apple graphics snapshot")
    return bytes(raw)


@dataclass(frozen=True)
class Grant:
    epoch: int
    context: int
    lane: int
    event: int
    scratch: int
    pages: tuple

    def encode(self, stream):
        if type(self.pages) is not tuple or len(self.pages) != 10:
            raise ValueError("expected ten AGX pages")
        return words(stream, self.epoch, self.context, self.lane, self.event, self.scratch, *self.pages)


@dataclass(frozen=True)
class Work:
    command: bytes
    slot: int
    encoder: int
    tx: int
    tail: int
    stamp: int
    data: bytes


class GraphicsEndpoint:
    """Authenticate the handoff before sending the first ASC power request."""
    def __init__(self, board):
        self.board = board
        self.mailbox = Mailbox()
        self.started = self.online = self.quiesced = False

    def boot(self, bundle, handoff, role, epoch, base):
        if self.started or not isinstance(bundle, Bundle):
            raise ValueError("expected a fresh device and signed Apple bundle")
        action = self.mailbox.start_graphics(bundle, handoff, role, epoch, base)
        self.started = True
        try:
            self.board.send(action.low, action.high)
            result = self.mailbox.pump(self.board)
            if result.kind != Kind.READY:
                raise OSError("graphics endpoint unavailable")
            return ASC.pack(result.low, result.high)
        except BaseException:
            self.quiesce()
            raise

    def quiesce(self):
        """Stop the coprocessor before invalidating the scratch or application pages."""
        self.online = False
        if not self.started:
            return False
        if not self.quiesced:
            self.mailbox.step(Event.TIMEOUT)
            self.quiesced = self.mailbox.recover(self.board).kind == Kind.RETIRED
        return self.quiesced


class Agx(GraphicsEndpoint):
    """One context on a dedicated compute channel and event ring."""
    def __init__(self, board, grant):
        super().__init__(board)
        if not isinstance(grant, Grant):
            raise ValueError("invalid AGX grant")
        grant.encode(0)
        self.grant = grant
        self.state = bytearray(22*8)
        self.pending = None
        self.cid = self.stamp = 0
        self.loan = None

    def start(self, bundle, handoff):
        g = self.grant
        proof = self.boot(bundle, handoff, "agx", g.epoch, g.scratch)
        self.owner = (self.mailbox.stream, g.epoch, g.context, g.pages[-1])
        try:
            if engine().call("compute", self.state, g.encode(self.mailbox.stream), proof) != READY:
                raise ValueError("invalid AGX page grant or readiness receipt")
            self.online = True
            if self.board.install(g, self.owner) != self.owner:
                raise OSError("work queue install failed")
        except BaseException:
            self.close()
            raise

    def key(self):
        return (*self.owner, self.cid, self.stamp)

    def _advance(self, op, data=b""):
        return engine().call("event", self.state, words(*self.key(), op), data)

    def _fence(self, *, reset):
        ack = self.board.drain(self.key(), reset)
        if type(ack) is not tuple or len(ack) != 6:
            return 0
        return engine().call("event", self.state, words(*ack, FENCED), b"")

    def close(self):
        """A stale or missing reset or fence leaves all loan state intact."""
        if self.online:
            self.online = False
            self._advance(TIMEOUT)
            self.pending = RESET
        if not self.quiesce():
            return False
        if self.pending == RESET:
            if self._advance(RESET_DONE) != UNMAP:
                return False
            self.pending = UNMAP
        if self.pending == UNMAP:
            if self._fence(reset=True) != REAP:
                return False
            self.loan = None
            self.pending = REAP
        return True

    def submit(self, tile, cid):
        if not self.online or self.loan is not None or type(tile) is not bytes:
            raise ValueError("unavailable compute queue or mutable tile")
        descriptors = words(*self.owner, cid, len(tile))
        views = snapshot(self.board.queues(), 192)
        cmd = bytearray(48)
        notice = bytearray(56)
        if engine().call("dispatch", self.state, descriptors, views, cmd, notice) != POST:
            raise ValueError("refused AGX transfer")
        slot, encoder, tx, tail, self.stamp, low, high = unpack("<7Q", notice)
        self.cid = cid
        self.loan = Work(bytes(cmd), slot, encoder, tx, tail, self.stamp, tile.ljust(PAGE, b"\0"))
        try:
            self.board.write(self.loan)
            self.board.send(low, high)
            for _ in range(64):
                message = self.mailbox.pump(self.board)
                if message.kind != Kind.APPLICATION:
                    raise OSError("AGX endpoint unavailable")
                head = engine().call("event_head", bytes(self.state))
                sample = ASC.pack(message.low, message.high) + snapshot(self.board.sample(head), 256)
                result = self._advance(FLAG, sample)
                if result not in (POLL, UNMAP):
                    raise OSError("fault or invalid AGX event")
                self.board.consume(engine().call("event_head", bytes(self.state)))
                if result == UNMAP:
                    if self._fence(reset=False) != RESUME:
                        raise OSError("DART invalidation failed")
                    self.loan = None
                    return self.stamp
            raise OSError("AGX event budget exhausted")
        except BaseException:
            self.close()
            raise

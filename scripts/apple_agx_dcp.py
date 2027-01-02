"""Ordered board interface for Apple application endpoints and DART loans."""
from dataclasses import dataclass
from functools import lru_cache
from struct import pack, unpack, unpack_from

from astral_firmware import Bundle
from display import Plane, Presentation
import local_library
from rtkit import ASC, Event, Kind, Mailbox, word

PAGE = 16384
READY, POST, POLL, UNMAP, RESUME, RESET, REAP = range(1, 8)
FLAG, TIMEOUT, RESET_DONE, FENCED, VBLANK = range(1, 6)


@lru_cache(maxsize=1)
def engine():
    return local_library.load("drivers/apple_agx_dcp", "apple_gpu", {
        "compute": ("word_buffer", "words", "bytes"),
        "dispatch": ("word_buffer", "words", "bytes", "buffer", "word_buffer"),
        "event": ("word_buffer", "words", "bytes"),
        "event_head": ("words",),
        "display": ("word_buffer", "words", "bytes", "bytes"),
        "flip": ("word_buffer", "words", "bytes", "buffer"),
        "scanout": ("word_buffer", "words", "bytes", "buffer"),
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


@dataclass(frozen=True)
class Panel:
    epoch: int
    channel: int
    hz: int
    width: int
    height: int
    stride: int
    scratch: int
    tx: int
    rx: int
    commands: int
    responses: int
    frames: tuple

    def encode(self, stream, plane):
        if type(self.frames) is not tuple or len(self.frames) != 3:
            raise ValueError("expected three surface addresses")
        return words(stream, self.epoch, plane, self.channel, self.hz,
                     self.width, self.height, self.stride, self.scratch,
                     self.tx, self.rx, self.commands, self.responses, *self.frames)

    def bgra(self, rgba):
        """The staging page belongs to the display even if the compositor dies."""
        stride = self.width*4
        if len(rgba) != stride*self.height:
            raise ValueError("invalid RGBA image")
        size = self.stride*self.height
        raw = bytearray((size + PAGE-1) & -PAGE)
        for y in range(self.height):
            src = rgba[y*stride:(y+1)*stride]
            i = y*self.stride
            for dst, start in enumerate((2, 1, 0, 3)):
                raw[i+dst:i+stride:4] = src[start::4]
        return bytes(raw)


@dataclass(frozen=True)
class Frame:
    plane: int
    epoch: int
    serial: int
    iova: int
    pixels: bytes


@dataclass(frozen=True)
class Flip:
    slot: int
    message: bytes
    payload: bytes


@dataclass(frozen=True)
class Latch:
    ticket: Presentation
    swap: int
    tick: int


class Dcp(GraphicsEndpoint):
    """One AFK disp0-service and one independently observed VBlank source."""
    def __init__(self, board, panel):
        super().__init__(board)
        if not isinstance(panel, Panel):
            raise ValueError("expected display grant")
        panel.encode(0, 1)
        self.panel = panel
        self.plane = None
        self.state = bytearray(27*8)
        self.loans = {}
        self.front = self.tick = self.swap = self.serial = self.drained = 0
        self.pending = None

    def start(self, bundle, handoff):
        p = self.panel
        proof = self.boot(bundle, handoff, "dcp", p.epoch, p.scratch)
        try:
            self.plane = Plane(p.width, p.height, epoch=p.epoch)
            self.owner = (self.mailbox.stream, p.epoch, self.plane.plane)
            grant = p.encode(self.owner[0], self.owner[2])
            service, channel, headers = self.board.channel()
            if (service != b"disp0-service" or word(channel) != p.channel
                    or engine().call("display", self.state, grant, proof,
                                      snapshot(headers, 384)) != READY):
                raise ValueError("invalid DCP grant, ring or service")
            self.online = True
            if self.board.install(p, self.owner) != self.owner:
                raise OSError("DCP mappings unavailable")
        except BaseException:
            self.close()
            raise

    def _advance(self, op, proof=None, sample=b"", packet=None):
        if proof is None:
            proof = (*self.owner, self.serial, 0, 0, 0)
        if type(proof) is not tuple or len(proof) != 7:
            return 0
        key = words(*proof[:4], op, *proof[4:])
        return engine().call("scanout", self.state, key, sample,
                             packet if packet is not None else bytearray())

    def _drain(self, key, reset):
        receipt = self.board.drain(key, reset)
        if receipt is None:
            return 0
        return self._advance(FENCED, receipt)

    def close(self):
        if self.plane:
            self.plane.close()
            self.plane = None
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
            # TX identifies the aggregate drain of both AFK pages and both rings.
            for addr in (*self.panel.frames, self.panel.tx)[self.drained:]:
                key = (*self.owner, self.serial, addr, 0, 0)
                want = REAP if self.drained == 3 else UNMAP
                if self._drain(key, True) != want:
                    return False
                self.drained += 1
            self.loans.clear()
            self.pending = REAP
        return True

    def _commit(self, packet):
        for i in range(3):
            slot, _, low, high = unpack_from("<IIQQ", packet)
            length, = unpack_from("<I", packet, 156)
            self.board.publish(Flip(slot, bytes(packet[24:152]), bytes(packet[152:152+length])))
            self.board.send(low, high)
            message = self.mailbox.pump(self.board)
            if message.kind != Kind.APPLICATION:
                raise OSError("DCP endpoint unavailable")
            data = ASC.pack(message.low, message.high) + snapshot(self.board.sample(), 540)
            result = self._advance(FLAG, sample=data, packet=packet)
            if result != (POLL if i == 2 else POST):
                raise OSError("invalid EPIC response")
            self.board.consume(unpack_from("<I", packet, 4)[0])
        return unpack_from("<I", packet)[0]

    def _offer(self, rgba, due):
        p = self.panel
        addr = p.frames[self.serial % 3]
        serial = self.serial+1
        key = words(*self.owner, serial, addr, p.height*p.stride, due)
        headers = snapshot(self.board.queues(), 384)
        packet = bytearray(384)
        if addr in self.loans or engine().call("flip", self.state, key, headers, packet) != POST:
            raise OSError("DCP scanout unavailable")
        self.serial = serial
        self.loans[addr] = Frame(self.owner[2], p.epoch, serial, addr, p.bgra(rgba))
        self.board.map(self.loans[addr])
        swap = self._commit(packet)
        receipt = self.board.latch((*self.owner, serial, addr, swap, due))
        if receipt is None or self._advance(VBLANK, receipt) != (UNMAP if self.front else RESUME):
            raise OSError("missing or invalid VBlank")
        tick = receipt[-1]
        if self.front:
            retired = (*self.owner, serial-1, self.front, swap, tick)
            if self._drain(retired, False) != RESUME:
                raise OSError("DCP invalidation failed")
            del self.loans[self.front]
        self.front, self.tick, self.swap = addr, tick, swap

    def present(self, paint, *, due=None):
        if not self.online:
            raise ValueError("closed display")
        first = self.tick + 1_000_000_000//self.panel.hz
        due = first if due is None else word(due)
        if not first <= due < (1 << 64)-1:
            raise ValueError("invalid display deadline")
        try:
            ticket = self.plane.present(paint, lambda view: self._offer(view, due), tick=due)
            return Latch(ticket, self.swap, self.tick)
        except BaseException:
            self.close()
            raise

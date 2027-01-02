"""Host transport for the AD102 Vesper driver. No unmediated PCI or MMIO.

A board provides immutable queue snapshots and separate acknowledgements of
FWSEC, reset and VT-d invalidation. Tests use a scripted board.
"""
from dataclasses import dataclass
from functools import lru_cache
from struct import pack, unpack_from

from astral_firmware import Bundle, Window
from castore_hash import digest
import local_library
from pcie import Aperture
import rendezvous

PAGE = 4096
CHANNEL, COPY, COMPUTE = 0xc56f, 0xc7b5, 0xc9c0
READY, POLL, UNMAP, RESUME, RESET, REAP = range(1, 7)
COMPLETED, TIMEOUT, RESET_DONE, DRAINED = range(1, 5)


@lru_cache(maxsize=1)
def engine():
    return local_library.load("drivers/nv_ad102", "ad102", {
        "initialized": ("bytes", "u64"),
        "request": ("words", "u64", "u64", "buffer"),
        "reply": ("words", "u64", "u64", "bytes"),
        "program": ("words", "u64", "u64", "u64", "buffer", "buffer"),
        "radix3": ("words", "words", "word_buffer"),
        "reserve": ("word_buffer", "words"),
        "start": ("word_buffer", "words", "bytes", "buffer"),
        "bind_reply": ("word_buffer", "u64", "bytes", "buffer"),
        "submit": ("word_buffer", "words", "bytes", "buffer", "buffer"),
        "event": ("word_buffer", "words", "bytes"),
    }, ("drivers/nv_ad102/gpfifo",))


def words(*items):
    if any(type(n) is not int or not 0 <= n < 1 << 64 for n in items):
        raise ValueError("invalid AD102 word")
    return pack(f"<{len(items)}Q", *items)


def snapshot(raw, size):
    """Reject truncated or overlong wire records before converting or copying."""
    if type(raw) not in (bytes, bytearray) or len(raw) != size:
        raise OSError("invalid AD102 queue snapshot")
    return bytes(raw)


@dataclass(frozen=True)
class Bootstrap:
    window: Window
    parts: tuple
    address: int
    tables: bytes

    def summary(self):
        return dict(address=self.address, pages=len(self.tables)//PAGE,
                    blake3=digest(self.tables).hex())


def prepare(bundle, window):
    """Collect authenticated data first, then describe just the GSP pages."""
    if not isinstance(bundle, Bundle) or bundle.target != "ad102" or not isinstance(window, Window):
        raise ValueError("expected an AD102 firmware grant")
    parts = bundle.stage(window)
    gsp = parts[0]
    physical = range(gsp.iova, gsp.iova+len(gsp.pages), PAGE)
    table = bytearray(PAGE*(2+(len(physical)+511)//512))
    grant = words(window.domain, window.pasid, window.epoch, window.base, window.size)
    address = engine().call("radix3", grant, words(*physical), table)
    if not address or address < parts[-1].iova+len(parts[-1].pages):
        raise ValueError("insufficient or invalid space for the firmware page tables")
    return Bootstrap(window, parts, address, bytes(table))


@dataclass(frozen=True)
class Tile:
    owner: tuple
    iova: int
    cid: int
    stamp: int
    data: bytes


class Channel:
    """Single writer with one unreturned Nucleus loan. No reuse after reset."""
    def __init__(self, board, window, objects, arena, iova):
        if len(objects) != 12 or not isinstance(window, Window):
            raise ValueError("invalid GSP object grant")
        self.board = board
        self.aperture = None
        self.window = window
        self.owner = (window.domain, window.pasid, window.epoch)
        self.iova = iova
        self.grant = words(*objects, *self.owner, window.base, window.size, arena, iova)
        self.state = bytearray(22*8)
        self.loan = None
        self.stamp = self.cid = self.tail = 0
        self.online = False
        self._pending = None

    def start(self, bundle):
        if self.online or self._pending is not None or self.loan:
            raise ValueError("AD102 channel already used")
        boot = prepare(bundle, self.window)
        rendezvous.project(rendezvous.Protocol.GSP)
        if engine().call("reserve", self.state, self.grant) != READY:
            raise ValueError("invalid GSP address space")
        self.aperture = Aperture(self.board.pcie, self.owner)
        self.aperture.start()
        self._pending = RESET
        try:
            self._bind(boot)
        except BaseException:
            self._event(TIMEOUT)
            self.recover()
            raise

    def _bind(self, boot):
        evidence, initial = self.board.bootstrap(boot, self.aperture)
        cmd = bytearray(PAGE)
        if type(evidence) is not tuple or len(evidence) != 7:
            raise OSError("missing AD102 bootstrap evidence")
        action = engine().call("start", self.state, words(*evidence), snapshot(initial, PAGE), cmd)
        for index, expected in enumerate((CHANNEL, COPY, COMPUTE)):
            if action != expected:
                raise OSError("GSP refused initialization or allocation")
            # Only validated, immutable pages cross the control boundary.
            handle = unpack_from("<I", cmd, 88)[0]
            msg = self.board.exchange(index, bytes(cmd))
            if msg is None:
                raise OSError("GSP allocation timed out")
            msg = snapshot(msg, PAGE)
            action = engine().call("bind_reply", self.state, self.owner[2], msg, cmd)
            if action in (0, RESET):
                raise OSError("invalid or stale GSP response")
            returned, kind = unpack_from("<II", msg, 88)
            receipt = rendezvous.complete(rendezvous.Protocol.GSP, self.owner[2], expected, kind, returned)
            if receipt != handle:
                raise OSError("wrong GSP object")
        if action != READY:
            raise OSError("incomplete GSP bind")
        self._pending = None
        self.online = True

    def _event(self, op, data=b"", ack=None):
        if op in (RESET_DONE, DRAINED):
            if type(ack) is not tuple or len(ack) != 6 or any(
                    type(n) is not int or not 0 <= n < 1 << 64 for n in ack):
                return 0
            key = ack
        else:
            key = (*self.owner, self.iova, self.cid, self.stamp)
        return engine().call("event", self.state, words(*key, op), data)

    def _invalidate(self):
        result = self.board.invalidate((*self.owner, self.iova, self.cid, self.stamp))
        return self._event(DRAINED, ack=result)

    def recover(self):
        """A failed reset or drain keeps the outstanding loan in the driver."""
        if self._pending == RESET:
            proof = self.board.reset((*self.owner, self.iova, self.cid, self.stamp))
            if self._event(RESET_DONE, ack=proof) != UNMAP:
                return False
            self._pending = UNMAP
        if self._pending == UNMAP and self.aperture.close() and self._invalidate() == REAP:
            self._pending = REAP
            self.loan = None
            return True
        return False

    def close(self):
        """Stop submissions. Keep all grants until reset and drain complete."""
        if self.online:
            if self.loan is not None or self._event(TIMEOUT) != RESET:
                raise ValueError("AD102 submit still in progress")
            self.online = False
            self._pending = RESET
        return self._pending == REAP or self.recover()

    def submit(self, tile, cid):
        if not self.online or self.loan is not None or type(tile) is not bytes:
            raise ValueError("unavailable channel or mutable tile")
        userd = snapshot(self.board.userd(), 512)
        loan = words(*self.owner, self.iova, cid, len(tile))
        push, entries = bytearray(256), bytearray(16)
        decision = engine().call("submit", self.state, loan, userd, push, entries)
        if not decision:
            raise ValueError("refused AD102 submission")
        first = self.tail
        self.stamp, self.tail = decision >> 32, decision & 0xffffffff
        self.cid = cid
        self.loan = Tile(self.owner, self.iova, cid, self.stamp, tile.ljust(PAGE, b"\0"))
        try:
            self.board.post(self.loan, bytes(push), first, bytes(entries), self.tail)
            for _ in range(64):
                message = self.board.completion()
                if message is None:
                    raise OSError("missing GPU completion")
                result = self._event(COMPLETED, snapshot(message, 16))
                if result == POLL:
                    continue
                if result == UNMAP and self._invalidate() == RESUME:
                    self.loan = None
                    return self.stamp
                raise OSError("invalid GPU completion or missing VT-d drain")
            raise OSError("GPU completion timed out")
        except BaseException:
            self.online = False
            self._event(TIMEOUT)
            self._pending = RESET
            self.recover()
            raise

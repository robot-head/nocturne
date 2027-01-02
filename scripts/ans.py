"""Single-flight ANS queue and Oxbow adapter for a scripted T8132 board.

Vesper owns the register plan, command bytes, CQ phase, loan validation,
and all release decisions. No physical device or MMIO is accessed here.
"""
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
import os
from struct import iter_unpack, pack, unpack
from threading import RLock

import dart
import local_library
from oxbow import BLOCK, Volume as Oxbow, _check
from rtkit import ASC, Kind, Mailbox, REGION, WAKE, word

PAGE = 4 * BLOCK
FLUSH, WRITE, READ, CREATE = range(4)
(REJECT, CONFIGURE, POST_ADMIN, POST_IO, POLL, INVALIDATE_TCB, RING_HEAD,
 UNMAP, DONE, RESET, REAP, INSTALL_IO) = range(12)
CQE, TCB_STATUS, HEAD_SET, DART_FENCE, TIMEOUT, RESET_DONE, IO_BASES_SET = range(1, 8)


@lru_cache(maxsize=1)
def engine():
    return local_library.load("drivers/ans", "ans", {
        "attach": ("word_buffer", "words", "bytes", "word_buffer"),
        "submit": ("word_buffer", "words", "buffer", "buffer"),
        "advance": ("word_buffer", "words", "bytes"),
    }, ("drivers/rtkit", "drivers/transport"))


def words(*values):
    return pack(f"<{len(values)}Q", *(word(v) for v in values))


@dataclass(frozen=True)
class Loan:
    owner: tuple
    cid: int
    iova: int
    direction: int
    frame: bytearray


class Queue:
    """Single writer. An unacknowledged drain leaves the frame pinned."""
    def __init__(self, mailbox, board, blocks, *, domain=1, queues=0x800000,
                 data=0xa00000, writable=True):
        self.mailbox, self.board, self.data = mailbox, board, data
        self.owner = (domain, mailbox.epoch, mailbox.stream)
        self.seal = mailbox.ready
        self.state = bytearray(16*8)
        self.serial = self.cid = self.tag = 0
        self.loan = None
        self.failed = False
        self._pending = None
        ready = ASC.pack(self.seal, mailbox.epoch)
        grant = words(*self.owner, mailbox.base, queues, data, 1, blocks, int(writable),
                      board.lba_shift, board.boot_status)
        plan = bytearray(20*8)
        if engine().call("attach", self.state, grant, ready, plan) != CONFIGURE:
            raise ValueError("invalid ANS grant, boot status or power receipt")
        setup = tuple(iter_unpack("<QQ", plan))
        self.install = setup[8:]
        board.bind(self.owner)
        try:
            board.configure(setup[:8])
            self.execute(CREATE)
            self.execute(CREATE)
        except BaseException:
            self.close()
            raise

    def close(self):
        self.failed = True
        if self.loan is not None or self._pending is not None:
            raise OSError("ANS DMA still outstanding")
        self.board.close()

    def _event(self, event, value=0, status=0, packet=b"", *, owner=None):
        ack = words(*(self.owner if owner is None else owner),
                    self.serial, event, self.tag, value, status)
        return engine().call("advance", self.state, ack, packet)

    def _invalidate(self):
        owner, iova, cid = self.board.invalidate(self.loan)
        return self._event(DART_FENCE, iova, cid, owner=owner)

    def recover(self):
        """Complete a failed drain. A fresh controller is required for reuse."""
        if self._pending == RESET:
            owner, status = self.board.reset(self.owner)
            result = self._event(RESET_DONE, status=status, owner=owner)
            if result in (UNMAP, REAP):
                self._pending = result
        if self._pending == UNMAP and self._invalidate() == REAP:
            self._pending = REAP
        if self._pending == REAP:
            self.loan = self._pending = None
            return True
        return False

    def _complete(self, admin, sqe, tcb):
        if self.loan is not None:
            self.board.map(self.loan)
        packet = self.board.post(admin, self.tag, sqe, tcb)
        for _ in range(64):
            if packet is None:
                return RESET
            result = self._event(CQE, packet=packet)
            if result != POLL:
                break
            packet = self.board.poll(admin)
        if result != INVALIDATE_TCB:
            return result
        result = self._event(TCB_STATUS, status=self.board.invalidate_tcb(self.tag))
        if result & 255 != RING_HEAD:
            return result
        head = self.board.head(admin, result >> 8)
        result = self._event(HEAD_SET, head)
        if result == INSTALL_IO:
            sq, cq = self.board.set_io(self.install)
            return self._event(IO_BASES_SET, sq, cq)
        if result == UNMAP:
            return self._invalidate()
        return result

    def execute(self, op, lba=0, count=0, body=b""):
        if self.failed or self.loan is not None:
            raise OSError("ANS queue is unavailable")
        if (self.mailbox.ready, self.mailbox.epoch, self.mailbox.stream) != (self.seal, *self.owner[1:]):
            self.failed = True
            raise OSError("lost RTKit power or queue incarnation")
        if len(body) != (count*BLOCK if op == WRITE else 0) or count > 4:
            raise ValueError("invalid ANS payload")
        payload = op in (READ, WRITE)
        fields = (self.cid+1, 0, self.data, op, PAGE) if payload else (0,)*5
        request = words(*self.owner, *fields, op, lba, count)
        sqe, tcb = bytearray(64), bytearray(128)
        result = engine().call("submit", self.state, request, sqe, tcb)
        if result & 255 not in (POST_ADMIN, POST_IO):
            raise ValueError("invalid ANS command or exhausted loan ids")
        self.serial += 1
        self.tag = result >> 8
        if payload:
            self.cid += 1
            frame = bytearray(PAGE)
            frame[:len(body)] = body
            self.loan = Loan(self.owner, self.cid, self.data, op, frame)
        try:
            outcome = self._complete(result & 255 == POST_ADMIN, bytes(sqe), bytes(tcb))
            if outcome != DONE:
                raise OSError("ANS command failed or timed out")
        except BaseException:
            self.failed = True
            self._pending = self._event(TIMEOUT)
            self.recover()
            raise
        self.loan = None
        return bytes(frame[:count*BLOCK]) if op == READ else b""


class FileBoard:
    """Independent, synchronous consumer of the SQE and NVMMU wire bytes."""
    boot_status = 0xde71ce55
    lba_shift = 12

    def __init__(self, fd, *, space=None):
        self.fd = fd
        self.space = space
        self.owns_space = space is None
        self.queues = []
        self.data = None
        self.blocks = os.fstat(fd).st_size // BLOCK
        self.live = None
        self.ready = False
        self.admin = self.io = 0
        self.active = self.invalidated = None

    def bind(self, owner):
        if self.space is None:
            self.space = dart.Space(owner)
        _check(self.space.owner == owner and not self.queues, "wrong ANS DART binding")

    def close(self):
        _check(self.active is None and self.live is None, "ANS queue has not drained")
        self.ready = False
        while self.queues:
            self.space.drain(self.queues[-1])
            self.queues.pop()
        if self.owns_space:
            self.space.close()

    def configure(self, setup):
        base = dict(setup)[0x28]
        _check(setup == ((0x24908, 1), (0x1210, 0x3f003f), (0x28100, 63),
                         (0x28108, base+4*PAGE), (0x28110, base+5*PAGE),
                         (0x28, base), (0x30, base+PAGE), (0x24, 0x3f003f)),
               "invalid NVMMU geometry")
        # Admin SQ/CQ, I/O SQ/CQ, then the two linear NVMMU tables.
        for k, mode in enumerate((dart.READ, dart.WRITE, dart.READ, dart.WRITE,
                                  dart.READ, dart.READ)):
            self.queues.append(self.space.map(base+k*PAGE, PAGE, mode))
        self.sq, self.cq = base+2*PAGE, base+3*PAGE

    def set_io(self, setup):
        _check(self.admin == 2 and setup == ((0x1208, self.cq), (0x1200, self.sq)),
               "missing T8132 queue addresses")
        self.ready = True
        return self.sq, self.cq

    def map(self, loan):
        _check(self.live is None and len(loan.frame) == PAGE and loan.owner == self.space.owner
               and loan.direction in (WRITE, READ), "bad DART map")
        self.live = loan
        mode = dart.WRITE if loan.direction == READ else dart.READ
        self.data = self.space.map(loan.iova, PAGE, mode)

    def _slot(self, queue, offset, length, mode):
        lease = self.queues[queue]
        self.space.access(lease, lease.base+offset, length, mode)

    def post(self, admin, tag, sqe, tcb):
        position = self.admin if admin else self.io
        _check(self.active is None and tag == position % 64, "TCB still active or wrong tag")
        self.active = tag
        self._slot(0 if admin else 2, tag*64, 64, dart.READ)
        self._slot(4 if admin else 5, tag*128, 128, dart.READ)
        op, flags, cid, ns, cmd, meta, prp, prp2, lba, nlb, hints, tags = unpack("<BBHI5QIIQ", sqe)
        _check(cid == tag and not (flags or cmd or meta or prp2 or hints or tags),
               "malformed SQE")
        direction = (2 if op & 1 else 1) if prp else 0
        _check(tcb == pack("<xBBxI16xQ96x", direction, tag, nlb, prp), "malformed NVMMU slot")
        if admin:
            expected = [(5, self.cq, 0x1003f0001), (1, self.sq, 0x10001003f0001)]
            _check(self.admin < 2 and not ns and not nlb and (op, prp, lba) == expected[self.admin],
                   "bad admin command")
        elif not self.ready or ns != 1:
            raise OSError("queue offline")
        elif op == FLUSH:
            _check(self.live is None and not (prp or lba or nlb), "bad flush")
            os.fdatasync(self.fd)
        else:
            _check(op in (READ, WRITE) and self.live is not None and op == self.live.direction
                   and prp == self.live.iova and nlb < 4 and lba+nlb < self.blocks,
                   "command outside ANS grant")
            size = (nlb+1)*BLOCK
            self.space.access(self.data, prp, size, dart.WRITE if op == READ else dart.READ)
            frame = self.live.frame
            _check(not any(frame[size:]), "unexpected data in DART frame padding")
            if op == READ:
                raw = os.pread(self.fd, size, lba*BLOCK)
                _check(len(raw) == size, "short ANS read")
                frame[:size] = raw
            else:
                _check(os.pwrite(self.fd, frame[:size], lba*BLOCK) == size, "short ANS write")
        self._slot(1 if admin else 3, tag*16, 16, dart.WRITE)
        return pack("<12xHH", tag, int(not position & 64))

    def poll(self, admin):
        return None

    def invalidate_tcb(self, tag):
        _check(tag == self.active, "NVMMU tag mismatch")
        self.invalidated = tag
        return 0

    def head(self, admin, next_head):
        current = self.admin if admin else self.io
        _check(self.invalidated == current % 64 and next_head == (current+1) % 64,
               "bad CQ doorbell")
        self.active = self.invalidated = None
        if admin:
            self.admin += 1
        else:
            self.io += 1
        return next_head

    def reset(self, owner):
        self.ready = False
        self.active = self.invalidated = None
        return owner, 0

    def invalidate(self, loan):
        _check(self.active is None and self.live is loan and self.data is not None,
               "unmap before TCB drain")
        self.space.drain(self.data)
        self.live = self.data = None
        return loan.owner, loan.iova, loan.cid


class Volume(Oxbow):
    """Exercise Oxbow's ordinary lock, journal and checkpoint paths through ANS."""
    def __init__(self, path, mailbox, *, adapter=FileBoard, **kwargs):
        self._mailbox, self._adapter = mailbox, adapter
        self._io = RLock()
        self._pending = bytearray()
        self._first = None
        super().__init__(path, **kwargs)

    def _recover(self, expected):
        self.queue = Queue(self._mailbox, self._adapter(self.fd), self.blocks)
        try:
            super()._recover(expected)
        except BaseException:
            self.queue.close()
            raise

    def close(self):
        try:
            super().close()
        finally:
            if self._closed:
                self.queue.close()

    def _read(self, lba):
        _check(0 <= lba < self.blocks, "LBA outside device")
        with self._io:
            base = lba & ~3
            offset = (lba-base)*BLOCK
            raw = self.queue.execute(READ, base, min(4, self.blocks-base))
            return raw[offset:offset+BLOCK]

    def _drain(self):
        if self._pending:
            self.queue.execute(WRITE, self._first, len(self._pending)//BLOCK, self._pending)
            self._pending.clear()
            self._first = None

    def _persist(self, phase, lba, raw):
        _check(0 <= lba < self.blocks and len(raw) == BLOCK, "invalid Oxbow write")
        if self._observe:
            self._observe(phase, lba, raw)
        with self._io:
            # Only coalesce consecutive foreground data. A checkpoint
            # from the other thread never consumes uncommitted pages.
            if phase != "data":
                self.queue.execute(WRITE, lba, 1, raw)
                return
            if self._pending and self._first + len(self._pending)//BLOCK != lba:
                self._drain()
            if not self._pending:
                self._first = lba
            self._pending.extend(raw)
            if len(self._pending) == PAGE:
                self._drain()

    def _barrier(self, phase):
        with self._io:
            if phase == "data-sync":
                self._drain()
            self.queue.execute(FLUSH)
        if self._observe:
            self._observe(phase, None, None)


class Coprocessor:
    """Scripted RTKit peer. Only requests scratch for advertised endpoints."""
    def __init__(self):
        self.incoming = deque()
        self.scratch = {}
        self.space = None
        self.leases = {}

    def send(self, low, high):
        if high:
            return
        if low == WAKE:
            self.incoming.extend([(0x100000000c000b, 0), (0x88000000000017, 0)])
        elif low == 0x50000400000002:
            self.incoming.extend((0x10400000000000, ep) for ep in (1, 2, 4))
            self.incoming.append((0x70000000000020, 0))
        elif low == 0x60000000000010:
            self.incoming.append((0x70000000000010, 0))
        elif low in (0xb0000000000020, 0xb0000000000010):
            self.incoming.append((low, 0))

    def receive(self):
        return self.incoming.popleft() if self.incoming else None

    def map_zeroed(self, stream, epoch, address, size):
        if self.space is None:
            self.space = dart.Space((1, epoch, stream))
        _check(self.space.owner == (1, epoch, stream) and address not in self.scratch,
               "duplicate or stale RTKit scratch request")
        self.scratch[address] = bytearray(size)
        lease = self.space.map(address, size, dart.BOTH)
        self.leases[address] = lease
        self.space.access(lease, address, size, dart.BOTH)
        return epoch, address, size

    def invalidate(self, stream, epoch, base, size):
        _check(self.space.owner == (1, epoch, stream) and size == REGION
               and all(base <= k <= base+size-len(v) for k, v in self.scratch.items()),
               "wrong RTKit scratch aperture")
        while self.leases:
            address = next(iter(self.leases))
            self.space.drain(self.leases[address])
            del self.leases[address], self.scratch[address]
        self.space.close()
        return epoch, stream, base


@contextmanager
def model(path, volume, store, root, handoff):
    """Check the pinned firmware measurements before opening the disk."""
    from astral_cli import subdirectory
    from astral_firmware import Bundle
    from astral_store import Store
    box, peer = Mailbox(), Coprocessor()
    with Store(store) as packages, subdirectory(handoff) as directory:
        action = box.start_ans(Bundle(packages, root, "t8132"), directory, 1, 0x400000)
    peer.send(action.low, action.high)
    _check(box.pump(peer).kind == Kind.READY and len(peer.scratch) == 3, "RTKit boot failed")
    try:
        with Volume(path, box, volume=volume, adapter=lambda fd: FileBoard(fd, space=peer.space)) as fs:
            yield fs
    finally:
        _check(box.pump(peer, stop=True).kind == Kind.RETIRED, "RTKit stop failed")

"""A local partitioned pod with crash recovery at service boundaries."""
from enum import Enum
from functools import wraps
from struct import Struct
from threading import RLock

import rendezvous
from pod_ledger import DURABLE, RETIRED, Group, Lease, Op, Rejected, Window
from pod_storage import Entry, MAX_GROUPS, Queue, digest, require
from pod_transport import Drop, Lost, PAGE, frame, write
from wallet import Right

ACK = Struct("<QH")


class Cut(Enum):
    NONE = "none"
    PREPARED = "prepared"
    BEFORE_WRITE = "before-write"
    BEFORE_PERSIST = "before-persist"
    SYNCED = "synced"
    PERSISTED = "persisted"
    INVALIDATED = "invalidated"
    DRAINED = "drained"
    ORIGIN_ACK = "origin-ack"
    TARGET_ACK = "target-ack"
    LOST_REPLY = "lost-reply"


class Interrupted(TimeoutError):
    def __init__(self, point):
        super().__init__("exchange interrupted at "+point.value)
        self.point = point


def stop(cut, point):
    if cut == point:
        raise Interrupted(point)


def serialized(fn):
    @wraps(fn)
    def invoke(self, *args, **kwargs):
        with self._lock:
            self._queue.active()
            return fn(self, *args, **kwargs)
    return invoke


def message_id(fields):
    return int.from_bytes(digest(fields)[:8], "little") or 1


def target(g):
    return g.sequence if g.action == Op.MOVE else g.image


class Pod:
    def __init__(self, directory, wallet):
        self._wallet = wallet
        self._lock = RLock()
        self._live = set()
        self._queue = Queue(directory, wallet)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        with self._lock:
            self._queue.close()

    def _admin(self):
        require(self._wallet, Right.POD | Right.ADMIN)

    def _find(self, group):
        if type(group) is not int or group not in self._queue.entries:
            raise Rejected("missing group")
        return self._queue.entries[group]

    def _authorize(self, lease):
        if type(lease) is not Lease:
            raise PermissionError("expected an execution lease")
        row = self._find(lease.group)
        if lease != row.state.lease():
            raise PermissionError("stale execution lease")
        return row

    @serialized
    def inspect(self, group):
        self._admin()
        return self._find(group).state

    @serialized
    def create(self, group, owner, pages):
        self._admin()
        q = self._queue
        frame(group, 1, pages)
        if len(q.entries) >= MAX_GROUPS or group in q.entries:
            raise Rejected("no free group slot or duplicate group")
        g = Group.new(q.fabric, group, len(q.nodes), owner, len(pages)//PAGE)
        row = Entry(g, digest(pages))
        q.persist(row, owner, g.image, pages)
        q.commit(row)
        return g.lease()

    @serialized
    def load(self, lease):
        row = self._authorize(lease)
        return self._queue.read(row, lease.owner, row.state.image)

    @serialized
    def save(self, lease, pages):
        old = self._authorize(lease)
        if type(pages) is not bytes or len(pages) != old.state.pages*PAGE:
            raise Rejected("a task cannot change its working set")
        updated = old.state.step(Op.SAVE)
        row = Entry(updated, digest(pages))
        self._queue.persist(row, updated.owner, updated.image, pages)
        self._queue.commit(row)
        return updated.lease()

    def _change(self, row, op, *, capture=None, **kw):
        if self._find(row.state.group) != row:
            raise Rejected("stale queue entry")
        packet = row.state.request(op, **kw)
        new = Entry(row.state.apply(packet), row.digest)
        self._queue.commit(new)
        if capture is not None:
            capture.transition(row, packet, new)
        return new

    def _retire(self, row, cut=Cut.NONE, capture=None):
        # A software window lives only inside a synchronous native call.
        # A completed return or a fresh exclusive mount proves no producer
        # remains. A timeout on its own is never sufficient.
        g = row.state
        if g.group in self._live:
            raise BlockingIOError("provider still has a live write")
        if g.phase & DURABLE:
            self._queue.read(row, g.peer, target(g))
        if g.phase & 3 == 0:
            row = self._change(row, Op.INVALIDATE, capture=capture)
            stop(cut, Cut.INVALIDATED)
        if row.state.phase & 3 != RETIRED:
            row = self._change(row, Op.DRAIN, capture=capture)
            stop(cut, Cut.DRAINED)
        for node, point in ((g.owner, Cut.ORIGIN_ACK), (g.peer, Cut.TARGET_ACK)):
            if row.state.waiting & (1 << (node-1)):
                row = self._change(row, Op.HART, extra=node, capture=capture)
                stop(cut, point)
        return self._change(row, Op.FINISH, capture=capture)

    @serialized
    def recover(self, group):
        self._admin()
        row = self._find(group)
        if row.state.action:
            row = self._retire(row)
        if row.state.owner:
            self._queue.read(row, row.state.owner, row.state.image)
        return row.state

    @serialized
    def revoke(self, group):
        self._admin()
        row = self._find(group)
        if row.state.owner and row.state.action != Op.REVOKE:
            row = self._change(row, Op.REVOKE)
        if row.state.action:
            row = self._retire(row)
        return row.state

    @serialized
    def collect(self):
        self._admin()
        for node in range(1, len(self._queue.nodes)+1):
            self._queue.collect(node)

    @serialized
    def transfer(self, lease, peer, *, action=Op.MOVE, kind=Window.TYPE2, cut=Cut.NONE,
                 capture=None):
        current = self._authorize(lease)
        if (not isinstance(action, Op) or action not in (Op.MOVE, Op.COPY)
                or not isinstance(kind, Window) or not isinstance(cut, Cut)):
            raise Rejected("invalid transfer")
        if capture is not None:
            from pod_trace import Capture
            require(self._wallet, Right.POD | Right.TRACE)
            if type(capture) is not Capture or capture.record.count or capture.record.busy:
                raise Rejected("expected an unused transfer recorder")
        rendezvous.project(rendezvous.Protocol.POD)
        pages = self.load(lease)
        # The provider can reuse a short key. Every receipt also carries
        # the fabric, group, epoch and full-width committed write sequence.
        key = (current.state.sequence % 0xffffffff)+1
        row = self._change(current, action, peer=peer, key=key, kind=kind,
                           extra=self._queue.used(), capture=capture)
        stop(cut, Cut.PREPARED)
        g = row.state
        drop = {Cut.BEFORE_WRITE: Drop.BEFORE_WRITE,
                Cut.BEFORE_PERSIST: Drop.BEFORE_PERSIST}.get(cut, Drop.NONE)
        self._live.add(g.group)
        try:
            received = write(g.group, g.sequence, pages, drop)
        except Lost as error:
            # The RNIC reported an exact retirement even on this drop.
            self._live.remove(g.group)
            if capture is not None:
                capture.transport(row, pages, error.cut)
            raise Interrupted(cut) from error
        self._live.remove(g.group)
        if capture is not None:
            capture.transport(row, pages, Drop.NONE, received)
        self._queue.persist(row, peer, target(g), received)
        stop(cut, Cut.SYNCED)
        row = self._change(row, Op.PERSIST, capture=capture)
        stop(cut, Cut.PERSISTED)
        final = self._retire(row, cut, capture)
        stop(cut, Cut.LOST_REPLY)
        request = message_id(current.encode()+row.encode())
        acknowledgement = ACK.pack(g.sequence, peer)
        reply = message_id(acknowledgement+final.encode())
        rendezvous.complete(rendezvous.Protocol.POD, g.group, request, request, reply)
        return final.state.lease()

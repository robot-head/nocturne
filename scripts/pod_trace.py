"""Chronicle boundary evidence for a single transfer, replayed without live I/O."""
from dataclasses import dataclass

from chronicle import ADDRESS, PEER, Op as Effect, Record, Replay, Trace
from pod_ledger import EVENT, STATE, Group, Op, Rejected
from pod_storage import digest
from pod_transport import Drop, frame, receive
from rv64 import ROOT

SOURCE = (ROOT/"pod/ledger/src/lib.ves").read_bytes()
DECIDE = SOURCE.index(b"fn decide(")
WINDOW = SOURCE.index(b"fn window(")
LOAD = SOURCE.index(b"fn read(")


def require(ok):
    if not ok:
        raise Rejected("invalid pod trace")


def route(g, packet):
    op, *_, peer, _, _, _, hart = EVENT.unpack(packet)
    # Retirement and persistence receipts flow back from the target.
    sender = peer if op in (Op.PERSIST, Op.INVALIDATE, Op.DRAIN) or (
        op == Op.HART and hart == peer) else g.owner
    return sender, peer if sender == g.owner else g.owner


class Capture:
    """One optional recording. It contains the private page bytes."""
    def __init__(self):
        self.record = Record(SOURCE)

    def transition(self, row, packet, new):
        sender, receiver = route(row.state, packet)
        self.record.call(Effect.MESSAGE, sender, DECIDE, PEER.pack(receiver)+row.encode()+packet,
                         new.encode)

    def transport(self, row, pages, outcome, received=None):
        g = row.state
        wire = frame(g.group, g.sequence, pages)
        self.record.call(Effect.CXL, g.owner, WINDOW, PEER.pack(g.peer)+wire, lambda: bytes([outcome]))
        if outcome == Drop.NONE:
            self.record.call(Effect.DMA, g.peer, LOAD, ADDRESS.pack(0)+digest(wire), lambda: received)

    def seal(self):
        return self.record.seal()


@dataclass(frozen=True, slots=True)
class Receipt:
    events: int
    state: Group
    outcome: Drop | None
    page_digest: str


def audit(packet, root):
    """Check exact routing, order, target bytes and each Vesper ledger decision."""
    trace = Trace.load(SOURCE, packet, root)
    stream = Replay(trace)
    current = identity = outcome = None
    pending = None
    for event in trace.events:
        payload = event.request
        if pending is not None:
            pages, wire = pending
            result = stream.call(Effect.DMA, current.peer, LOAD, ADDRESS.pack(0)+digest(wire))
            require(result == pages)
            pending = None
            continue
        if event.op == Effect.CXL:
            require(current is not None and current.action in (Op.MOVE, Op.COPY)
                    and outcome is None and current.phase == 0)
            wire = payload[PEER.size:]
            pages = receive(current.group, current.sequence, wire)
            require(digest(pages) == identity)
            reply = stream.call(Effect.CXL, current.owner, WINDOW, PEER.pack(current.peer)+wire)
            require(len(reply) == 1)
            outcome = Drop(reply[0])
            if outcome == Drop.NONE:
                pending = pages, wire
            continue
        require(event.op == Effect.MESSAGE and
                len(payload) == PEER.size+STATE.size+32+EVENT.size)
        data = payload[PEER.size:]
        before = Group.load(data[:STATE.size])
        tag, request = data[STATE.size:-EVENT.size], data[-EVENT.size:]
        code = Op(EVENT.unpack(request)[0])
        if current is None:
            require(not before.action and code in (Op.COPY, Op.MOVE))
            identity = tag
        else:
            require(before == current and before.action and tag == identity and outcome == Drop.NONE)
            if code != Op.PERSIST:
                require(before.phase & 4)
        current = before.apply(request)
        sender, receiver = route(before, request)
        answer = stream.call(Effect.MESSAGE, sender, DECIDE, PEER.pack(receiver)+data)
        require(answer == current.encode()+identity)
    stream.finish()
    require(pending is None and current is not None)
    return Receipt(len(trace.events), current, outcome, identity.hex())

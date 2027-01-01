"""Folio and command-line views over one incremental module revision."""
from dataclasses import asdict, dataclass
import json

from blake3 import blake3

from atelier_front import boundary
from atelier_obligations import obligations
from atelier_revisions import Interval, Module, Queries
from atelier_scope import Symbols, View, analyze
from folio_metrics import BYTES

LIMIT = 4 << 20


def source_of(tree):
    return b"".join(tree.parts())


def update(module, tree):
    """Convert a Folio publication into one bounded UTF-8 splice."""
    if tree is module.rope:
        return module
    a, b = source_of(module.rope), source_of(tree)
    if a == b:
        return module
    bound = min(len(a), len(b))
    start = 0
    while start < bound and a[start] == b[start]:
        start += 1
    while not boundary(a, start) or not boundary(b, start):
        start -= 1
    tail = 0
    while tail < bound-start and a[-tail-1] == b[-tail-1]:
        tail += 1
    while not boundary(a, len(a)-tail) or not boundary(b, len(b)-tail):
        tail -= 1
    return module.edit(start, len(a)-tail, b[start:len(b)-tail].decode("utf-8"))


def declaration(interval, index):
    item = interval.item
    return dict(index=index, kind=item.kind, name=item.name, status=item.status,
                span=dict(start=interval.at, end=interval.end))


def describe(module):
    return dict(source=blake3(source_of(module.rope)).hexdigest(),
                bytes=module.rope.summary.size, interface=module.exported.digest.hex(),
                diagnostics=[asdict(d) for d in module.diagnostics],
                declarations=[declaration(item, i) for i, item in enumerate(module.intervals)])


def location(span, at):
    return asdict(span.shift(at)) if span is not None else None


def lane_value(lane, at):
    b = lane.binding
    return dict(name=b.name, passing=b.passing, type=b.type, modes=lane.modes, owned=lane.owned,
                binding=location(b.span, at), visible=lane.visible+at, end=lane.end+at,
                used=location(lane.used, at))


def hole_value(hole, at):
    return dict(name=hole.name, expected=hole.expected, direct=hole.direct,
                span=location(hole.span, at), models=hole.models, fuel=hole.fuel, stack=hole.stack,
                live=[lane_value(l, at) for l in hole.live], delta=[l.binding.name for l in hole.delta])


@dataclass(frozen=True, slots=True)
class Inspection:
    index: int
    interval: Interval
    view: View
    goals: tuple

    def report(self):
        at = self.interval.at
        v = self.view
        return dict(**declaration(self.interval, self.index),
                    result=v.header.result if v.header else None,
                    effects=v.header.effects if v.header else (),
                    grades=[asdict(g) for g in v.header.grades] if v.header else (),
                    lanes=[lane_value(l, at) for l in v.lanes],
                    holes=[hole_value(h, at) for h in v.holes],
                    tiles=[dict(kind=t.kind, message=t.message, span=location(t.span, at),
                                binding=location(t.binding, at)) for t in v.tiles],
                    goals=[dict(label=g.label, span=location(g.span, at),
                                **asdict(g.verdict)) for g in self.goals])


class Lense:
    def __init__(self):
        self.scopes = Queries(self._scope)
        self.goals = Queries(obligations)
        self.module = None
        self.symbols = None

    def _scope(self, item, module, imports):
        if self.symbols is None:
            self.symbols = Symbols(module, imports)
        return analyze(item, self.symbols)

    def publish(self, tree):
        module = Module.read(tree) if self.module is None else update(self.module, tree)
        if module is not self.module:
            self.symbols = None
            self.scopes.publish("file", module)
            self.goals.publish("file", module)
            self.module = module
        return module

    def demand(self, index, *, solve=True):
        if type(index) is not int or not 0 <= index < len(self.module.intervals):
            raise ValueError("unknown declaration")
        return Inspection(index, self.module.intervals[index], self.scopes.demand("file", index),
                          self.goals.demand("file", index) if solve else ())

    def at(self, byte, *, solve=True):
        if type(byte) is not int or not 0 <= byte <= self.module.rope.summary.size:
            raise ValueError("cursor outside module")
        self.module.rope.position(byte, BYTES)
        index = self.module.locate(byte)
        return self.demand(index, solve=solve) if index is not None else None

    def named_holes(self):
        for i, interval in enumerate(self.module.intervals):
            if b"?" in interval.item.text:
                for h in self.demand(i, solve=False).view.holes:
                    yield dict(declaration=i, **hole_value(h, interval.at))


def message(value):
    text = json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False)
    if len(text) > LIMIT:
        raise ValueError("editor response exceeds 4 MiB")
    return text

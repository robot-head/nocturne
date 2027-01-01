"""Bounded, local hole completion. An accepted ghost still needs an explicit edit."""
from dataclasses import dataclass
from itertools import islice, product

from blake3 import blake3

from atelier_checker import checker
from atelier_front import Span
from atelier_rank import Context, Mark, Proposal, rank
from atelier_revisions import Module
from atelier_scope import Hole, Symbols, WORD_MAX, analyze

INTEGER = {prefix+str(bits) for prefix in ("i", "u") for bits in (8, 16, 32, 64)}


def digest(*names):
    raw = b"\0".join(name.encode("utf-8") for name in names)
    return int.from_bytes(blake3(raw).digest(8), "little") or 1


@dataclass(frozen=True, slots=True)
class Candidate:
    expression: str
    proposal: Proposal


@dataclass(frozen=True, slots=True)
class Ghost:
    text: str
    score: float
    event: int


@dataclass(frozen=True, slots=True)
class Completion:
    module: Module
    location: Span
    hole: Hole
    ghosts: tuple[Ghost, ...]
    declined: tuple[tuple[str, str], ...]

    def accept(self, current, index):
        if current is not self.module:
            raise ValueError("ghost belongs to a previous revision")
        if type(index) is not int or not 0 <= index < len(self.ghosts):
            raise IndexError("unknown ghost")
        return current.edit(self.location.start, self.location.end, self.ghosts[index].text)


def context(hole):
    if not hole.direct or not hole.expected:
        raise ValueError("incomplete or ambiguous context")
    if hole.fuel is None or hole.stack is None:
        raise ValueError("symbolic or unresolved resource budget")
    brand = digest(*hole.models) if hole.models else 0
    return Context(digest(hole.expected), (1 << len(hole.delta))-1, hole.fuel, hole.stack, brand)


def candidates(hole, ctx, symbols, owner):
    """A small typed grammar. Never splice arbitrary suggested source strings."""
    def build(text, typ, moved, cost, stack, safe, family, features):
        # Resolve ownership by binder identity, and compare complete type
        # names before encoding the compact ranker input.
        mask = 0
        for lane in moved:
            if lane.linear:
                flag = 1 << hole.delta.index(lane)
                safe &= not (mask & flag)
                mask |= flag
        actual = ctx.expected if typ == hole.expected else 0
        return Candidate(text, Proposal(actual, mask, cost, stack, ctx.model, bool(safe),
                                        family, features))

    for lane in reversed(hole.live):
        p = lane.binding
        movable = lane.owned or p.type in INTEGER or p.type == "bool" or "copy" in lane.modes
        yield build(p.name, p.type, (lane,), 0, 0, movable, 1, 0x1011)
    if hole.expected in INTEGER:
        for i in (0, 1):
            yield build(str(i), hole.expected, (), 0, 0, True, 2, 0x1000)
    elif hole.expected == "bool":
        for b in ("true", "false"):
            yield build(b, "bool", (), 0, 0, True, 3, 0x1000)

    for name, fn in symbols.calls.items():
        if (name == owner or not name.isidentifier() or fn.result != hole.expected or
                fn.effects or not fn.simple or len(fn.args) > 4):
            continue
        sources = [tuple(l for l in hole.live if l.binding.type == p.type) for p in fn.args]
        if any(not s for s in sources):
            continue
        cost = fn.grade("Fuel")
        stack = fn.grade("Stack")
        # An undeclared callee budget cannot consume an assumed zero units
        # in a bounded caller. The checker also checks all declared effects.
        for chosen in islice(product(*sources), 8):
            parts, moved, safe = [], [], True
            for p, lane in zip(fn.args, chosen, strict=True):
                if p.passing not in ("in", "inout"):
                    moved.append(lane)
                    if lane.linear or p.passing == "sink" or "affine" in lane.modes:
                        safe &= lane.owned and chosen.count(lane) == 1
                if p.passing == "inout":
                    safe &= lane.binding.passing == "inout" and chosen.count(lane) == 1
                parts.append((p.passing+" " if p.passing else "")+lane.binding.name)
            expression = name+"("+", ".join(parts)+")"
            fuel = cost.literal if cost and cost.literal is not None else WORD_MAX
            peak = stack.literal if stack and stack.literal is not None else WORD_MAX
            yield build(expression, fn.result, moved, fuel, peak, safe, 4, 0x0133)


def complete(module, byte, events=(), limit=4):
    """Return only complete replacements that pass the actual standalone checker."""
    if type(limit) is not int or not 1 <= limit <= 8:
        raise ValueError("invalid proposal count")
    index = module.locate(byte)
    if index is None:
        raise ValueError("no declaration at cursor")
    entry = module.intervals[index]
    symbols = Symbols(module)
    view = analyze(entry.item, symbols)
    hole = next((h for h in view.holes if h.span.start <= byte-entry.at <= h.span.end), None)
    if not hole:
        raise ValueError("no named hole at cursor")
    location = hole.span.shift(entry.at)
    ctx = context(hole)
    batch = tuple(islice(candidates(hole, ctx, symbols, entry.item.name), 64))
    if not batch:
        return Completion(module, location, hole, (), ())
    scores = rank(ctx, [c.proposal for c in batch], events)
    pending, rejected = [], []
    for candidate, score in zip(batch, scores, strict=True):
        if score.mark == Mark.Consistent:
            pending.append(Ghost(candidate.expression, score.score, ctx.event(candidate.proposal.family)))
        else:
            rejected.append((candidate.expression, score.mark.name))
    # Bound fresh module checks per request even if every completion fails.
    source = b"".join(module.rope.parts())
    ghosts = []
    for ghost in sorted(pending, key=lambda g: (-g.score, g.text))[:8]:
        revision = source[:location.start]+ghost.text.encode()+source[location.end:]
        report = checker().query(revision)
        if report.clean:
            ghosts.append(ghost)
            if len(ghosts) >= limit:
                break
        else:
            rejected.append((ghost.text, report.refusal or report.findings[0].code))
    return Completion(module, location, hole, tuple(ghosts), tuple(rejected))

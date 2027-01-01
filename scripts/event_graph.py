"""Positional edit graph with transient Fugue ordering during a merge.

Steady state is a base, immutable edits and a visible sequence. Replaying
a branch reconstructs its causal view by filtering fragments by birth and
erasure events. A fragment is split only at a splice boundary, never per
code point. Vesper orders both hidden and visible parts of the same tree.
"""
from dataclasses import dataclass

from fugue import RIGHT, traverse
from sumtree import SumTree

EVENTS = 8192
FAN_IN = 128
MAX_BYTES = 32 << 20
MAX_WORK = 16 << 20


def valid(ok, why="invalid document history"):
    if not ok:
        raise ValueError(why)


def natural(n, *, start=0):
    return type(n) is int and start <= n < 1 << 64


@dataclass(frozen=True, order=True, slots=True)
class Dot:
    actor: int
    number: int

    def __post_init__(self):
        valid(natural(self.actor, start=1) and natural(self.number, start=1))


@dataclass(frozen=True, slots=True)
class Edit:
    dot: Dot
    time: int
    parents: tuple[Dot, ...]
    at: int
    erase: int
    text: str

    def __post_init__(self):
        valid(type(self.dot) is Dot and natural(self.time, start=1))
        valid(type(self.parents) is tuple and len(self.parents) <= FAN_IN
              and all(type(d) is Dot for d in self.parents))
        valid(tuple(sorted(set(self.parents))) == self.parents)
        valid(natural(self.at) and natural(self.erase) and type(self.text) is str)
        valid(self.erase or self.text, "empty edit")
        valid(len(self.text.encode()) <= MAX_BYTES)

    @property
    def key(self):
        return self.time, self.dot.actor, self.dot.number


@dataclass(frozen=True, slots=True)
class Plan:
    edits: tuple[Edit, ...]
    frontier: tuple[Dot, ...]
    ancestors: tuple[int, ...]
    prefix: int
    suffix: int
    size: int


def plan(base, history):
    """Require each edit's complete causal past and one chain per actor."""
    valid(len(history) <= EVENTS)
    edits = tuple(sorted(history, key=lambda op: op.key))
    size = len(base.encode())
    valid(size <= MAX_BYTES)
    ancestors, known, last, heads = [], {}, {}, set()
    prefix, suffix = len(edits), 0
    for i, op in enumerate(edits):
        size += len(op.text.encode())
        valid(size <= MAX_BYTES, "edit log exceeds its text budget")
        valid(op.dot not in known)
        previous = last.get(op.dot.actor)
        valid(op.dot.number == (previous.number+1 if previous else 1), "missing actor predecessor")
        past, tick, direct = 0, 0, 0
        for parent in op.parents:
            valid(parent in known, "missing or cyclic dependency")
            j = known[parent]
            direct |= 1 << j
            past |= ancestors[j]
            tick = max(tick, edits[j].time)
        valid(op.time == tick+1 and not direct & past, "noncanonical causal frontier")
        past |= direct
        valid(previous is None or past & (1 << known[previous]), "forked actor")
        ancestors.append(past)
        last[op.dot.actor], known[op.dot] = op.dot, i
        heads.difference_update(op.parents)
        heads.add(op.dot)
        # No conflict metadata is needed before the earliest concurrent
        # event or after the last event with a missing predecessor.
        missing = ((1 << i)-1) ^ past
        if missing:
            prefix = min(prefix, (missing & -missing).bit_length()-1)
            suffix = i+1
    valid(len(heads) <= FAN_IN, "too many concurrent heads")
    return Plan(edits, tuple(sorted(heads)), tuple(ancestors), prefix, max(prefix, suffix), size)


@dataclass(slots=True)
class Part:
    birth: int
    lo: int
    hi: int
    erased: int = 0

    @property
    def length(self):
        return self.hi-self.lo


@dataclass(frozen=True, slots=True)
class Anchor:
    birth: int
    offset: int
    side: int


class Walker:
    def __init__(self, text, graph):
        self.graph = graph
        self.runs = {0: text}
        self.parts = {0: [Part(0, 0, len(text))]} if text else {}
        self.parents = {0: None}
        self.work = 0

    def sequence(self, past):
        rows, refs, start, end = [], [None], {}, {}
        for birth, pieces in self.parts.items():
            if birth and not past & (1 << (birth-1)):
                continue
            self.work += len(pieces)
            valid(self.work <= MAX_WORK, "merge budget exhausted")
            key = self.graph.edits[birth-1].key if birth else (0, 0, 0)
            anchor = self.parents[birth]
            if anchor is None:
                parent, side = 0, 1
            else:
                side = anchor.side
                index = end if side else start
                parent = index[anchor.birth, anchor.offset]
            for part in pieces:
                rows.append((*key, part.lo, parent, side, int(not (part.erased & past))))
                refs.append(part)
                parent, side = len(rows), 1
                start[birth, part.lo] = end[birth, part.hi-1] = parent
        full, live = traverse(rows)
        return [(refs[x & (RIGHT-1)], bool(x & RIGHT)) for x in full], [refs[x] for x in live]

    def split(self, part, at):
        if not part.lo < at < part.hi:
            return
        pieces = self.parts[part.birth]
        i = pieces.index(part)
        pieces.insert(i+1, Part(part.birth, at, part.hi, part.erased))
        part.hi = at

    def apply(self, i):
        op = self.graph.edits[i]
        past = self.graph.ancestors[i]
        full, live = self.sequence(past)
        # Cut at both splice boundaries before taking anchors. Splitting
        # changes only the representation of the run, never its identity.
        pos, cut = 0, False
        stop = op.at+op.erase
        for part in live:
            limit = pos+part.length
            for boundary in (stop, op.at):
                if pos < boundary < limit:
                    self.split(part, part.lo+boundary-pos)
                    cut = True
            pos = limit
        valid(stop <= pos, "edit exceeds its causal document")
        if cut:
            full, live = self.sequence(past)
        previous, pos = None, 0
        for part in live:
            if pos < op.at:
                previous = part
            elif pos < stop:
                part.erased |= 1 << i
            else:
                break
            pos += part.length
        if not op.text:
            return
        # Fugue inserts as the predecessor's right child if possible.
        # Otherwise its immediate *structural* successor receives a left
        # child. That successor may be hidden by a concurrent deletion.
        if previous is None:
            before, has_right = -1, bool(full)
        else:
            before = next(k for k, (v, _) in enumerate(full) if v is previous)
            has_right = full[before][1]
        anchor = None
        if has_right:
            successor = full[before+1][0]
            anchor = Anchor(successor.birth, successor.lo, 0)
        elif previous is not None:
            anchor = Anchor(previous.birth, previous.hi-1, 1)
        birth = i+1
        self.runs[birth], self.parents[birth] = op.text, anchor
        self.parts[birth] = [Part(birth, 0, len(op.text))]

    def project(self, stop):
        _, live = self.sequence((1 << stop)-1)
        # Only the fragments born during a conflict have string backing.
        # Share untouched ranges of the common ancestor across replicas.
        result = SumTree(clock=self.graph.edits[stop-1].time)
        for p in live:
            run = self.runs[p.birth]
            fragment = (SumTree.from_text(run[p.lo:p.hi], self.graph.edits[p.birth-1].time)
                        if p.birth else run.slice(p.lo, p.hi))
            result = result.concat(fragment)
        return result


def splice(tree, op):
    valid(op.at+op.erase <= len(tree), "edit exceeds document")
    return tree.splice(op.at, op.erase, op.text, tick=op.time)


def replay_tree(tree, graph):
    for op in graph.edits[:graph.prefix]:
        tree = splice(tree, op)
    if graph.prefix < graph.suffix:
        walk = Walker(tree, graph)
        for i in range(graph.prefix, graph.suffix):
            walk.apply(i)
        tree = walk.project(graph.suffix)
    for op in graph.edits[graph.suffix:]:
        tree = splice(tree, op)
    return tree


def replay(base, graph):
    return replay_tree(SumTree.from_text(base), graph).text()

"""Persistent, height-balanced UTF-8 ropes for Folio and telemetry streams.

Every branch has 2..16 children of the same height. A splice touches
the two boundary paths. A saved root shares all unaffected subtrees.
Vesper validates every leaf and computes the cached monoidal summaries.
"""
from dataclasses import dataclass

from folio_metrics import BYTES, SCALAR, UTF16, LINES, LEAF, WIDTH, ZERO, Summary, branch, changed, leaf, offset


@dataclass(frozen=True, slots=True)
class Leaf:
    data: bytes
    summary: Summary
    height = 0


@dataclass(frozen=True, slots=True)
class Branch:
    children: tuple
    summary: Summary
    height: int


@dataclass(frozen=True, slots=True)
class Position:
    byte: int
    scalar: int
    utf16: int
    line: int
    column: int
    column16: int


def _leaf(data, tick):
    if not data:
        return None
    return Leaf(data, leaf(data, tick))


def _branch(children):
    if not children:
        return None
    if len(children) == 1:
        return children[0]
    height = children[0].height
    if len(children) > WIDTH or any(c.height != height for c in children):
        raise ValueError("unbalanced rope")
    return Branch(tuple(children), branch([c.summary for c in children]), height+1)


def _at_boundary(data, i):
    while 0 < i < len(data) and data[i] & 0xc0 == 0x80:
        i -= 1
    return i


def _build(chunks, tick):
    """Accept arbitrary byte boundaries, including partial UTF-8 scalars."""
    pending = bytearray()
    # Carry a single partial branch per level. Avoid an array of all leaves.
    levels = []

    def submit(node):
        level = node.height
        if len(levels) <= level:
            levels.append([])
        levels[level].append(node)
        if len(levels[level]) == WIDTH:
            group, levels[level] = levels[level], []
            submit(_branch(group))

    for piece in chunks:
        if not isinstance(piece, (bytes, bytearray, memoryview)):
            raise TypeError("expected byte chunks")
        with memoryview(piece).cast("B") as view:
            pos = 0
            while pos < len(view):
                stop = min(pos+LEAF+1-len(pending), len(view))
                pending.extend(view[pos:stop])
                pos = stop
                if len(pending) > LEAF:
                    cut = _at_boundary(pending, LEAF)
                    if cut == 0:
                        raise ValueError("invalid UTF-8 run")
                    submit(_leaf(bytes(pending[:cut]), tick))
                    del pending[:cut]
    if pending:
        submit(_leaf(bytes(pending), tick))
    node = None
    for group in reversed(levels):
        node = _join(node, _branch(group))
    return node


def _partition(children):
    if len(children) <= WIDTH:
        return (_branch(children),)
    split = len(children)//2
    return (_branch(children[:split]), _branch(children[split:]))


def _stitch(left, right):
    """Return one or two nodes at the taller input's height."""
    if left.height > right.height:
        parts = left.children
        return _partition(parts[:-1]+_stitch(parts[-1], right))
    if right.height > left.height:
        parts = right.children
        return _partition(_stitch(left, parts[0])+parts[1:])
    if left.height:
        return _partition(left.children+right.children)
    a, b = left.data, right.data
    if len(a)+len(b) > LEAF and min(len(a), len(b)) >= LEAF//4:
        return left, right
    data = a+b
    clock = max(left.summary.clock, right.summary.clock)
    if len(data) <= LEAF:
        return (_leaf(data, clock),)
    cut = _at_boundary(data, len(data)//2)
    return _leaf(data[:cut], clock), _leaf(data[cut:], clock)


def _join(left, right):
    if left is None:
        return right
    if right is None:
        return left
    return _branch(_stitch(left, right))


def _update(node, start, erase, data, tick):
    """Try one donated cell per ancestor. Fall back on split or rebalance."""
    if not node.height:
        a = offset(node.data, SCALAR, start)
        b = a if not erase else offset(node.data, SCALAR, start+erase)
        size = len(node.data)-(b-a)+len(data)
        if not LEAF//4 <= size <= LEAF:
            return None
        return _leaf(node.data[:a]+data+node.data[b:], tick)
    for i, child in enumerate(node.children):
        if start+erase <= child.summary.chars:
            fresh = _update(child, start, erase, data, tick)
            if fresh is None:
                return None
            children = node.children[:i]+(fresh,)+node.children[i+1:]
            metrics = changed([c.summary for c in node.children], i, fresh.summary)
            return Branch(children, metrics, node.height)
        if start < child.summary.chars:
            return None
        start -= child.summary.chars
    return None


def _split(node, at):
    if at == 0:
        return None, node
    if node.summary.chars == at:
        return node, None
    if not node.height:
        where = offset(node.data, SCALAR, at)
        return _leaf(node.data[:where], node.summary.clock), _leaf(node.data[where:], node.summary.clock)
    for i, child in enumerate(node.children):
        if at <= child.summary.chars:
            a, b = _split(child, at)
            return (_join(_branch(node.children[:i]), a),
                    _join(b, _branch(node.children[i+1:])))
        at -= child.summary.chars
    raise IndexError("split outside rope")


def _parts(node, start, stop):
    if node is None or start >= stop:
        return
    if not node.height:
        zero = 0 if not start else offset(node.data, SCALAR, start)
        end = len(node.data) if stop == node.summary.chars else offset(node.data, SCALAR, stop)
        yield node.data[zero:end]
        return
    for child in node.children:
        size = child.summary.chars
        if start < size:
            yield from _parts(child, max(0, start), min(stop, size))
        start, stop = start-size, stop-size
        if stop <= 0:
            break


def _prefix(node, metric, target):
    if not target:
        return ZERO
    if target == node.summary[metric] and metric != LINES:
        return node.summary
    if not node.height:
        end = offset(node.data, metric, target)
        return leaf(node.data[:end])
    complete = []
    for child in node.children:
        extent = child.summary[metric]
        if target <= extent:
            tail = _prefix(child, metric, target)
            return branch([*complete, tail]) if complete else tail
        complete.append(child.summary)
        target -= extent
    raise IndexError("offset outside rope")


@dataclass(frozen=True, slots=True)
class SumTree:
    root: Leaf | Branch | None = None
    clock: int = 0

    @classmethod
    def from_chunks(cls, chunks, clock=0):
        if type(clock) is not int or not 0 <= clock < 1 << 64:
            raise ValueError("invalid document clock")
        return cls(_build(chunks, clock), clock)

    @classmethod
    def from_text(cls, text, clock=0):
        if type(text) is not str:
            raise TypeError("expected text")
        return cls.from_chunks((text.encode(),), clock)

    @property
    def summary(self):
        return (self.root.summary if self.root else ZERO)._replace(clock=self.clock)

    def __len__(self):
        return self.root.summary.chars if self.root else 0

    def parts(self, start=0, end=None):
        if end is None:
            end = len(self)
        if type(start) is not int or type(end) is not int or not 0 <= start <= end <= len(self):
            raise IndexError("range outside rope")
        return _parts(self.root, start, end)

    def text(self, start=0, end=None):
        return b"".join(self.parts(start, end)).decode()

    def position(self, index, metric=SCALAR):
        if type(metric) is not int or not 0 <= metric <= LINES:
            raise ValueError("unknown coordinate")
        if type(index) is not int or not 0 <= index <= self.summary[metric]:
            raise IndexError("coordinate outside rope")
        v = _prefix(self.root, metric, index)
        return Position(v.size, v.chars, v.units, v.lines, v.column, v.column16)

    def at(self, line, column=0, *, utf16=False):
        if type(column) is not int or column < 0:
            raise IndexError("invalid column")
        start = self.position(line, LINES)
        point = (self.position(start.utf16+column, UTF16) if utf16
                 else self.position(start.scalar+column))
        if point.line != line:
            raise IndexError("column beyond end of line")
        return point

    def line(self, number):
        start = self.position(number, LINES).scalar
        end = len(self) if number == self.summary.lines else self.position(number+1, LINES).scalar-1
        return self.text(start, end)

    def slice(self, start, end):
        if type(start) is not int or type(end) is not int or not 0 <= start <= end <= len(self):
            raise IndexError("range outside rope")
        _, right = _split(self.root, start)
        part, _ = _split(right, end-start)
        return SumTree(part, self.clock)

    def concat(self, other):
        if not isinstance(other, SumTree):
            raise TypeError("expected another SumTree")
        return SumTree(_join(self.root, other.root), max(self.clock, other.clock))

    def splice(self, start, erase, text, *, tick=None):
        if type(start) is not int or type(erase) is not int or not 0 <= start <= start+erase <= len(self):
            raise IndexError("edit outside rope")
        clock = self.clock+1 if tick is None else tick
        if type(clock) is not int or not self.clock <= clock < 1 << 64:
            raise ValueError("nonmonotone edit clock")
        if type(text) is not str:
            raise TypeError("expected text")
        if self.root and self.root.height and len(text) <= LEAF:
            updated = _update(self.root, start, erase, text.encode(), clock)
            if updated is not None:
                return SumTree(updated, clock)
        added = SumTree.from_text(text, clock)
        left, rest = _split(self.root, start)
        _, right = _split(rest, erase)
        return SumTree(_join(_join(left, added.root), right), clock)

    def replace_many(self, edits, *, tick=None):
        """Positions belong to one snapshot. Resolve disjoint edits right to left."""
        if not edits:
            return self
        points = sorted(edits, key=lambda e: e[0], reverse=True)
        clock = self.clock+1 if tick is None else tick
        result, prev = self, len(self)+1
        for at, length, text in points:
            if at == prev or at+length > prev:
                raise ValueError("ambiguous concurrent cursors")
            result = result.splice(at, length, text, tick=clock)
            prev = at
        return result

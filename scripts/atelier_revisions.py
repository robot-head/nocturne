"""Persistent Folio source intervals, export equality and demand-driven editor queries."""
from bisect import bisect_right
from dataclasses import dataclass, field
from struct import pack

from blake3 import blake3

from atelier_front import MAX_SOURCE, Span, parse
from folio_metrics import BYTES
from sumtree import SumTree


def frame(parts):
    return b"".join(pack("<I", len(item))+item for item in parts)


@dataclass(frozen=True, slots=True)
class Interface:
    signatures: bytes
    grades: bytes
    digest: bytes = field(init=False)

    def __post_init__(self):
        # Keep both full preimages. The small caller key is only a bucket.
        object.__setattr__(self, "digest", blake3(self.signatures).digest()+blake3(self.grades).digest())

    @property
    def caller_key(self):
        return int.from_bytes(self.digest[:8], "little") ^ int.from_bytes(self.digest[32:40], "little")


@dataclass(frozen=True, slots=True)
class Token:
    text: str
    kind: int
    span: Span


@dataclass(frozen=True, slots=True)
class Item:
    """All positions in an item are relative to its first token."""
    name: str
    kind: str
    text: bytes
    tokens: tuple[Token, ...]
    body: Span | None
    status: int

    def interface(self, *, private=False):
        values = tuple(t.text for t in self.tokens)
        if self.kind == "fn" and not self.status and self.body:
            prefix = tuple(t.text for t in self.tokens if t.span.end <= self.body.start)
            if "fn" in prefix and "@" not in prefix[:prefix.index("fn")]:
                if not private and "pub" not in prefix[:prefix.index("fn")]:
                    return None
                # Preserve generic bodies. Specializations can depend on them.
                name = prefix.index("fn")+1
                if (prefix[name+1:name+2] == ("(",)
                        and not self.name.startswith(("requires_", "ensures_", "invariant_"))):
                    values = prefix
        # Attribute expansion, impls, opaque declarations, type layouts and
        # macros are conservative dependencies. Avoid guessing their exports.
        split = values.index("eff") if "eff" in values else len(values)
        return (frame(s.encode() for s in values[:split]), frame(s.encode() for s in values[split:]))


@dataclass(frozen=True, slots=True)
class Interval:
    at: int
    item: Item

    @property
    def end(self):
        return self.at+len(self.item.text)


def entries(tree):
    leaves = tree.significant()
    decls = tree.declarations
    # The editor grammar can split a composite mode prefix and can restart
    # at "use model" inside a balanced body. Recover only whole token ranges.
    # Keep diagnostics and a nonzero status, so these intervals cannot become
    # an early cutoff across a parse failure.
    braces, stack = {}, []
    if tree.diagnostics:
        for leaf in leaves:
            value = leaf.span.text(tree.source)
            if value == "{":
                stack.append(leaf.span.start)
            elif value == "}" and stack:
                braces[stack.pop()] = leaf.span.end
    cursor = i = 0
    modifiers = {"pub", "linear", "affine", "copy", "lifo", "pinned",
                 "uncontended", "contended", "wire", "+"}
    while i < len(decls):
        d = decls[i]
        i += 1
        base = d.span.start
        while cursor < len(leaves) and leaves[cursor].span.end <= base:
            cursor += 1
        repair = False
        if d.kind == "other" and i < len(decls) and decls[i].kind in ("struct", "enum"):
            j = cursor
            while j < len(leaves) and leaves[j].span.start < decls[i].span.start:
                if leaves[j].span.text(tree.source) not in modifiers:
                    break
                j += 1
            if j > cursor and j < len(leaves) and leaves[j].span.start == decls[i].span.start:
                d, i, repair = decls[i], i+1, True
        end, body = d.span.end, d.body
        if d.kind == "fn" and body and body.start in braces and braces[body.start] > end:
            finish = braces[body.start]
            j = i
            while j < len(decls) and decls[j].span.end <= finish:
                j += 1
            if j > i and decls[j-1].span.end == finish:
                i, end, body, repair = j, finish, Span(body.start, finish), True
        tokens = []
        while cursor < len(leaves) and leaves[cursor].span.start < end:
            leaf = leaves[cursor]
            tokens.append(Token(leaf.span.text(tree.source), leaf.kind, leaf.span.shift(-base)))
            cursor += 1
        name = d.name.text(tree.source) if d.name else ""
        body = body.shift(-base) if body else None
        yield Interval(base, Item(name, d.kind, tree.source[base:end], tuple(tokens), body,
                                  d.status or int(repair)))


def interface(rows, *, private=False):
    parts = [p for row in rows if (p := row.item.interface(private=private)) is not None]
    return Interface(frame(p[0] for p in parts), frame(p[1] for p in parts))


@dataclass(frozen=True, slots=True)
class Module:
    rope: SumTree
    intervals: tuple[Interval, ...]
    starts: tuple[int, ...]
    exported: Interface
    local: Interface
    diagnostics: tuple
    regional: bool
    parsed_bytes: int

    @classmethod
    def read(cls, rope):
        if isinstance(rope, str):
            rope = SumTree.from_text(rope)
        if not isinstance(rope, SumTree):
            raise TypeError("expected a Folio buffer")
        if rope.summary.size > MAX_SOURCE:
            raise ValueError("editor module exceeds the source limit")
        tree = parse(b"".join(rope.parts()), decorate=False)
        rows = tuple(entries(tree))
        if tree.refusal or tree.diagnostics or any(i.item.status for i in rows):
            # Even a broken public header must invalidate an old positive
            # result. The damaged bytes remain a usable editor snapshot.
            public = private = Interface(b"\xff"*4+tree.source, b"")
        else:
            public, private = interface(rows), interface(rows, private=True)
        return cls(rope, rows, tuple(i.at for i in rows), public, private,
                   tree.diagnostics, False, len(tree.source))

    def locate(self, byte):
        index = bisect_right(self.starts, byte)-1
        if index >= 0 and byte <= self.intervals[index].end:
            return index
        return None

    def edit(self, start, end, text):
        """Edit UTF-8 boundaries. Isolate a balanced, contained body replacement."""
        if not 0 <= start <= end <= self.rope.summary.size:
            raise IndexError("edit outside module")
        left, right = self.rope.position(start, BYTES), self.rope.position(end, BYTES)
        rope = self.rope.splice(left.scalar, right.scalar-left.scalar, text)
        if rope.summary.size > MAX_SOURCE:
            raise ValueError("editor module exceeds the source limit")
        idx = self.locate(start)
        if idx is None or self.diagnostics:
            return Module.read(rope)
        old = self.intervals[idx]
        item, at = old.item, old.at
        body = item.body
        if (item.kind != "fn" or item.status or not body
                or not at+body.start < start <= end < at+body.end):
            return Module.read(rope)
        chunk = item.text[:start-at]+text.encode()+item.text[end-at:]
        changed = parse(chunk, decorate=False)
        parts = tuple(entries(changed))
        if (changed.diagnostics or len(parts) != 1 or parts[0].at != 0 or parts[0].end != len(chunk)
                or parts[0].item.status or parts[0].item.kind != "fn"):
            return Module.read(rope)
        replacement = parts[0].item
        if (not replacement.body or replacement.body.start != body.start
                or replacement.body.end != len(chunk) or body.end != len(item.text)):
            return Module.read(rope)
        delta = len(chunk)-len(item.text)
        suffix = self.intervals[idx+1:]
        if delta:
            suffix = tuple(Interval(row.at+delta, row.item) for row in suffix)
        rows = self.intervals[:idx]+(Interval(at, replacement),)+suffix
        public = self.exported
        if item.interface() != replacement.interface():
            public = interface(rows)
        private = self.local
        if item.interface(private=True) != replacement.interface(private=True):
            private = interface(rows, private=True)
        return Module(rope, rows, tuple(i.at for i in rows), public, private, (), True, len(chunk))


class Queries:
    """Explicit import DAG. Keep results only for the current revision."""
    def __init__(self, analyze):
        self.analyze = analyze
        self.modules, self.inputs, self.cache = {}, {}, {}
        self.computations = 0

    def publish(self, name, module, deps=()):
        deps = tuple(deps)
        if (not name or not isinstance(module, Module) or len(deps) != len(set(deps))
                or any(dep not in self.modules for dep in deps)):
            raise ValueError("incomplete module dependencies")
        pending, seen = list(deps), set()
        while pending:
            dep = pending.pop()
            if dep == name:
                raise ValueError("module cycle")
            if dep not in seen:
                seen.add(dep)
                pending.extend(self.inputs[dep])
        self.modules[name] = module
        self.inputs[name] = deps
        live = {entry.item for entry in module.intervals}
        self.cache[name] = {item: state for item, state in self.cache.get(name, {}).items()
                            if item in live}

    def demand(self, name, index):
        module = self.modules[name]
        target = module.intervals[index].item
        deps = tuple((key, self.modules[key].exported) for key in self.inputs[name])
        context = module.local, deps
        saved = self.cache[name].get(target)
        if saved is None or saved[0] != context:
            result = self.analyze(target, module, tuple(self.modules[k] for k, _ in deps))
            saved = context, result
            self.cache[name][target] = saved
            self.computations += 1
        return saved[1]

"""Token and scope queries over a single immutable Folio revision.

Locations in these answers are relative to the enclosing declaration. The
source checker owns final typing. Unknown control flow can produce lifelines
for navigation, but never an inferred transfer of sole custody.
"""
from dataclasses import dataclass

from atelier_front import Span

MODES = {"linear", "pinned", "lifo", "contended", "uncontended", "affine", "copy"}
PASS = {"in", "inout", "sink"}
OPEN = {"(": ")", "{": "}", "[": "]"}
CLOSE = set(OPEN.values())
CONTROL = {"if", "else", "loop", "match", "for", "while", "handle", "with", "=>", "break",
           "continue", "defer", "gen", "spawn", "par", "async", "await"}
ARITH = {"+", "-", "*", "/", "%", "+%", "-%", "*%", "&", "|", "^",
         "<<%", ">>%", "&&", "||", "==", "!=", "<", ">", "<=", ">=", "!", "~"}
SCALARS = {"u8", "u16", "u32", "u64", "i8", "i16", "i32", "i64", "bool", "f32", "f64", "()"}
WORD_MAX = (1 << 64)-1


def pairs(values):
    """Bidirectional delimiter map. Report every unmatched location."""
    opening, missing, paired = [], [], {}
    for i, v in enumerate(values):
        if v in OPEN:
            opening.append(i)
        elif v in CLOSE:
            if not opening or OPEN[values[opening[-1]]] != v:
                missing.append(i)
            else:
                left = opening.pop()
                paired[left], paired[i] = i, left
    return paired, tuple(sorted(missing+opening))


def split(values, sep=","):
    depth = start = 0
    for i, name in enumerate(values):
        if name == sep and not depth:
            yield values[start:i]
            start = i+1
        depth += int(name in OPEN)-int(name in CLOSE)
    if start < len(values):
        yield values[start:]


def number(text):
    if len(text) <= 24 and text.isascii() and text.isdecimal():
        n = int(text)
        if n <= WORD_MAX:
            return n
    return None


@dataclass(frozen=True, slots=True)
class Grade:
    resource: str
    comparison: str
    expression: str

    @property
    def literal(self):
        return number(self.expression)


@dataclass(frozen=True, slots=True)
class Param:
    name: str
    passing: str
    type: str
    span: Span


@dataclass(frozen=True, slots=True)
class Signature:
    name: str
    args: tuple[Param, ...]
    result: str
    grades: tuple[Grade, ...]
    effects: tuple[str, ...]
    body: int
    simple: bool

    def grade(self, name):
        return next((g for g in self.grades if g.resource == name), None)


def signature(item):
    if item.kind != "fn" or not item.body:
        return None
    tokens = item.tokens
    values = tuple(t.text for t in tokens if t.span.end <= item.body.start)
    matched, missing = pairs(values)
    if "fn" not in values or missing:
        return None
    name = values.index("fn")+1
    start = name+1
    generic = values[start:start+1] == ("[",)
    if generic:
        start = matched[start]+1
    if values[start:start+1] != ("(",):
        return None
    at = start+1
    params = []
    simple = not generic and "@" not in values[:name]
    for arg in split(values[at:matched[start]]):
        if not arg or ":" not in arg:
            return None
        colon = arg.index(":")
        if (colon < 1 or colon+1 == len(arg) or not arg[colon-1].isidentifier()
                or any(a not in PASS | {"mut"} for a in arg[:colon-1])):
            return None
        direction = next((p for p in arg[:colon-1] if p in PASS), "")
        params.append(Param(arg[colon-1], direction, "".join(arg[colon+1:]),
                            tokens[at+colon-1].span))
        at += len(arg)+1
    at = matched[start]+1
    result = "()"
    if values[at:at+1] == ("->",):
        at += 1
        end = next((i for i in range(at, len(values)) if values[i] in (
            "where", "eff", "requires", "ensures", "try_ensures", "decreases")), len(values))
        result = "".join(values[at:end])
        at = end
    grades, effects = [], []
    if values[at:at+2] == ("eff", "["):
        end = matched[at+1]
        for effect in split(values[at+2:end]):
            if len(effect) >= 4 and effect[1] == "@" and effect[2] in ("<=", "=="):
                grades.append(Grade(effect[0], effect[2], " ".join(effect[3:])))
            else:
                effects.append("".join(effect))
        at = end+1
    return Signature(item.name, tuple(params), result, tuple(grades), tuple(effects),
                     len(values), simple and at == len(values))


def unique(rows):
    result = {}
    for name, entry in rows:
        result[name] = None if name in result else entry
    return {name: value for name, value in result.items() if value is not None}


class Symbols:
    def __init__(self, module, imports=()):
        items = tuple(i.item for m in (module, *imports) for i in m.intervals)
        self.calls = unique((h.name, h) for i in items if (h := signature(i)) is not None)
        self.modes = unique((i.name, self.attributes(i)) for i in items
                            if i.kind in ("struct", "enum"))

    @staticmethod
    def attributes(item):
        prefix = []
        for t in item.tokens:
            if t.text == item.kind:
                break
            if t.text in MODES:
                prefix.append(t.text)
        return tuple(prefix)


@dataclass(frozen=True, slots=True)
class Lane:
    binding: Param
    modes: tuple[str, ...]
    visible: int
    end: int
    used: Span | None

    @property
    def owned(self):
        return self.binding.passing not in ("in", "inout")

    @property
    def linear(self):
        return self.owned and "linear" in self.modes

    def live(self, offset):
        return self.visible <= offset < self.end and (not self.used or self.used.end > offset)


@dataclass(frozen=True, slots=True)
class Tile:
    span: Span
    kind: str
    message: str
    binding: Span | None = None


@dataclass(frozen=True, slots=True)
class Hole:
    name: str
    span: Span
    expected: str
    live: tuple[Lane, ...]
    models: tuple[str, ...]
    fuel: int | None
    stack: int | None
    direct: bool

    @property
    def delta(self):
        return tuple(l for l in self.live if l.linear)


@dataclass(frozen=True, slots=True)
class View:
    header: Signature | None
    lanes: tuple[Lane, ...]
    holes: tuple[Hole, ...]
    tiles: tuple[Tile, ...]


def limit(header, resource, spent):
    grade = header.grade(resource)
    if grade is None:
        return WORD_MAX
    if grade.literal is None or spent is None:
        return None
    return max(0, grade.literal-spent)


def expected(values, i, header, symbols, stack):
    # A named hole can be a tail, annotated initializer, return, or complete
    # argument. Avoid propagating the function result into a nested operator.
    prev = values[i-1]
    after = values[i+2:i+3]
    if prev == "=" and after == (";",):
        start = max(j for j in range(i) if values[j] in ("{", ";"))
        decl = values[start+1:i-1]
        if decl[:1] == ("let",) and ":" in decl:
            return "".join(decl[decl.index(":")+1:])
    if prev == "return" and after in ((";",), ("}",)):
        return header.result
    if prev in ("(", ",", "sink", "in", "inout") and after in ((")",), (",",)):
        if stack and values[stack[-1]] == "(":
            left = stack[-1]
            callee = symbols.calls.get(values[left-1])
            if callee:
                parts = tuple(split(values[left+1:i+2]))
                n = len(parts)-1
                if 0 <= n < len(callee.args) and parts[n][:-2] in ((), ("sink",), ("in",), ("inout",)):
                    return callee.args[n].type
    if prev in ("{", ";", "}") and after == ("}",) and stack == [header.body]:
        return header.result
    return ""


def let_binding(tokens, values, i, match, symbols, lookup):
    # Recognize simple identifiers. Delay visibility through the initializer.
    j = i+1
    if values[j:j+1] == ("mut",):
        j += 1
    if j >= len(values) or not values[j].isidentifier() or values[j] == "_":
        return None
    a = j+1
    while a < len(values) and values[a] not in ("=", ";", "}", "{"):
        a = match.get(a, a)+1 if values[a] in OPEN else a+1
    if a+1 >= len(values) or values[a] != "=" or (a != j+1 and values[j+1] != ":"):
        return None
    b = a+1
    while b < len(values) and values[b] not in (";", "}"):
        b = match.get(b, b)+1 if values[b] in OPEN else b+1
    if b >= len(values) or values[b] != ";":
        return None
    rhs = values[a+1]
    inferred = "".join(values[j+2:a])
    if not inferred:
        alias = lookup(rhs)
        if b == a+2 and alias:
            inferred = alias.binding.type
        elif b == a+2 and rhs in ("true", "false"):
            inferred = "bool"
        elif values[a+2:a+3] == ("(",) and rhs in symbols.calls:
            inferred = symbols.calls[rhs].result
        elif values[a+2:a+3] == ("{",) and rhs in symbols.modes:
            inferred = rhs
    return b, Param(values[j], "", inferred, tokens[j].span)


def analyze(item, symbols):
    tokens = item.tokens
    whole = Span(0, len(item.text))
    if len(tokens) > 8192:
        return View(None, (), (), (Tile(whole, "limit", "declaration too large for lifelines"),))
    values = tuple(t.text for t in tokens)
    match, missing = pairs(values)
    tiles = [Tile(tokens[i].span, "delimiter", "expected "+OPEN.get(values[i], "opening delimiter"))
             for i in missing]
    header = signature(item)
    if header is None or header.body >= len(values) or values[header.body] != "{":
        return View(header, (), (), tuple(tiles))

    table, holes, models, blocks, pending = [], [], [], [], {}
    uncertain = bool(missing) or not header.simple
    fuel = 0

    def cutoff(left):
        return tokens[match[left]].span.start if left in match else whole.end

    def define(param, start, end):
        kinds = symbols.modes.get(param.type.split("[")[0], ())
        table.append(Lane(param, kinds, start, end, None))

    def here(offset):
        names = {}
        for lane in table:
            if lane.visible <= offset < lane.end:
                names[lane.binding.name] = lane
        return tuple(l for l in names.values() if l.live(offset))

    def lookup(name):
        return next((l for l in reversed(table)
                     if l.binding.name == name and l.visible <= at < l.end), None)

    for arg in header.args:
        define(arg, tokens[header.body].span.end, cutoff(header.body))
    for i in range(header.body, len(tokens)):
        token = tokens[i]
        name, at, prev = token.text, token.span.start, values[i-1]
        following = values[i+1] if i+1 < len(values) else ""
        if i in pending:
            for param, end in pending.pop(i):
                define(param, token.span.end, end)
        if len(table) > 256 or len(holes) > 64 or len(tiles) > 1024:
            return View(header, (), (), (Tile(whole, "limit", "scope query exhausted"),))
        if name in OPEN:
            blocks.append(i)
        elif name in CLOSE:
            if blocks and match.get(i) == blocks[-1]:
                blocks.pop()
        if name in CONTROL:
            uncertain = True
            fuel = None
        if name == "let":
            found = let_binding(tokens, values, i, match, symbols, lookup)
            if found:
                stop, binding = found
                if blocks:
                    pending.setdefault(stop, []).append((binding, cutoff(blocks[-1])))
            else:
                # A destructure may introduce names that mask an outer one.
                uncertain = True
        if name == "use" and following == "model" and blocks:
            j = i+2
            while j < len(values) and values[j] not in (";", "{", "}"):
                j += 1
            if j < len(values) and values[j] == ";" and j > i+2:
                models.append(("".join(values[i+2:j]), cutoff(blocks[-1])))
        if name == "model" and prev == "with":
            if i+2 < len(values) and values[i+2] == "{":
                models.append((following, cutoff(i+2)))
        if name == "?":
            if (following.isidentifier() and token.span.end == tokens[i+1].span.start and
                    prev in ARITH | PASS | {"{", ";", "(", ",", "=", "return", "=>", "}"}):
                span = Span(at, tokens[i+1].span.end)
                target = expected(values, i, header, symbols, blocks)
                bindings = here(at)
                # An unknown owned type or shadowed linear name needs the full
                # checker. Never collapse two live obligations into one bit.
                live = tuple(l for l in table if l.live(at))
                safe = (not uncertain and len(live) == len(bindings) and len(live) <= 64
                        and all(l.binding.type in SCALARS or l.binding.type in symbols.modes
                                or not l.owned for l in live))
                holes.append(Hole(following, span, target, bindings,
                                  tuple(m for m, end in models if end > at),
                                  limit(header, "Fuel", fuel), limit(header, "Stack", 1), safe))
                tiles.append(Tile(span, "hole", "expected "+(target or "an expression")))
            else:
                for lane in here(at):
                    if lane.linear:
                        tiles.append(Tile(token.span, "unwind", "check E0402 before unwinding with "
                                          + lane.binding.name, lane.binding.span))
                uncertain = True
        if fuel is not None:
            if name in ARITH and not (name == "!" and prev.isidentifier()):
                fuel += 1
            elif following == "(" and name.isidentifier() and name not in PASS | {"return"}:
                callee = symbols.calls.get(name)
                grade = callee.grade("Fuel") if callee else None
                if grade and grade.literal is not None:
                    fuel += grade.literal
                else:
                    fuel = None

        # Record explicit transfers, a destructure or alias, and a returned
        # name. Member access and a borrow do not move the binding.
        if (prev in ("sink", "return") or
                (prev == "=" and following == ";") or
                (prev in ("{", ";", "}") and following == "}")):
            lane = lookup(name)
            if lane and lane.owned and ("linear" in lane.modes or "affine" in lane.modes):
                if lane.used:
                    tiles.append(Tile(token.span, "reuse", "check E0303 on "+name, lane.used))
                elif following not in (".", "[", "::", "("):
                    origin = table.index(lane)
                    younger = [l for l in table[origin+1:]
                               if l.live(at) and l.owned and "lifo" in l.modes]
                    if "lifo" in lane.modes and younger:
                        tiles.append(Tile(token.span, "order", "consume "+younger[-1].binding.name+
                                          " first", younger[-1].binding.span))
                    table[origin] = Lane(lane.binding, lane.modes, lane.visible,
                                                   lane.end, token.span)
    return View(header, tuple(table), tuple(holes), tuple(tiles))

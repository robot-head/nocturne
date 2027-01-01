"""In-process Vesper recovery syntax and highlighting for immutable UTF-8 revisions."""
from dataclasses import dataclass
from functools import lru_cache

from local_library import load
from local_program import sources
from rv64 import ROOT

MAX_SOURCE = 1 << 20
MAX_WORDS = 1 << 19
NONE = (1 << 64)-1
DECLARATIONS = ("fn", "struct", "enum", "effect", "trait", "impl", "model", "use", "other")
HIGHLIGHTS = ("control", "modal", "in", "inout", "sink", "linear", "mutate", "read",
              "linear-effect", "abortable", "type", "wire", "function", "literal",
              "proof", "punctuation", "comment", "space")
TRIVIA = {0, 1, 2, 85, 86}


@lru_cache(maxsize=1)
def engine():
    package = "atelier/frontend"
    dependencies = tuple(p.parent for p in sources(package)
                         if p.name == "Loom.toml" and p.parent != ROOT/package)
    return load(package, "frontend", {"analyze": ("bytes", "word_buffer"),
                                      "decorate": ("bytes", "word_buffer")}, dependencies)


def check(valid):
    if not valid:
        raise ValueError("invalid editor table")


@dataclass(frozen=True, slots=True, order=True)
class Span:
    start: int
    end: int

    def text(self, source):
        return source[self.start:self.end].decode("utf-8")

    def shift(self, size):
        return Span(self.start+size, self.end+size)


@dataclass(frozen=True, slots=True)
class Syntax:
    kind: int
    span: Span
    parent: int


@dataclass(frozen=True, slots=True)
class Diagnostic:
    code: int
    span: Span
    message: str


@dataclass(frozen=True, slots=True)
class Declaration:
    kind: str
    name: Span | None
    span: Span
    header: Span
    body: Span | None
    green: Span | None
    status: int


@dataclass(frozen=True, slots=True)
class Site:
    span: Span
    kind: int
    owner: int
    receiver: tuple[Span, ...]


@dataclass(frozen=True, slots=True)
class Highlight:
    span: Span
    style: str
    flags: int


@dataclass(frozen=True, slots=True)
class Tree:
    source: bytes
    leaves: tuple[Syntax, ...]
    nodes: tuple[Syntax, ...]
    diagnostics: tuple[Diagnostic, ...]
    declarations: tuple[Declaration, ...]
    sites: tuple[Site, ...]
    paint: tuple[Highlight, ...]
    refusal: int = 0

    def significant(self):
        return tuple(leaf for leaf in self.leaves if leaf.kind not in TRIVIA)


def boundary(data, pos):
    return 0 <= pos <= len(data) and (pos == len(data) or data[pos] & 0xc0 != 0x80)


def highlights(source, rows):
    prev = 0
    for word in rows:
        end, category, flags = word & 0xffffffff, word >> 32 & 65535, word >> 48
        check(prev < end and boundary(source, end) and category < len(HIGHLIGHTS))
        yield Highlight(Span(prev, end), HIGHLIGHTS[category], flags)
        prev = end
    check(prev == len(source))


def decode(source, rows, paint=()):
    """Validate counts and UTF-8 byte ranges before they touch a viewport."""
    pos = 0

    def take():
        nonlocal pos
        check(pos < len(rows))
        pos += 1
        return rows[pos-1]

    def span(optional=False):
        start, end = take(), take()
        if optional and start == end == NONE:
            return None
        check(start <= end and boundary(source, start) and boundary(source, end))
        return Span(start, end)

    def leaf():
        kind, region, parent = take(), span(), take()
        check(kind < 256 and parent < nn)
        return Syntax(kind, region, parent)

    def node(i):
        kind, parent, region = take(), take(), span()
        check(200 <= kind < 256 and (parent < i if i else parent == nn and kind == 200))
        return Syntax(kind, region, parent)

    def diagnostic():
        code, region, size = take(), span(), take()
        check(size <= len(rows)-pos)
        return Diagnostic(code, region, bytes(take() for _ in range(size)).decode("utf-8"))

    def declaration():
        kind = take()
        check(kind < len(DECLARATIONS))
        d = Declaration(DECLARATIONS[kind], span(True), span(), span(),
                        span(True), span(True), take())
        check(d.status < 3)
        return d

    def site():
        region, kind, owner, count = span(), take(), take(), take()
        check(owner < nd and (count == NONE or count+1 <= (len(rows)-pos)//2))
        return Site(region, kind, owner, () if count == NONE else tuple(span() for _ in range(count+1)))

    check(0 < len(rows) <= MAX_WORDS)
    status = take()
    if status:
        check(len(rows) == 1)
        region = Span(0, len(source))
        problem = Diagnostic(status, region, "Editor recovery limit reached")
        return Tree(source, (), (Syntax(200, region, 1),), (problem,), (), (), paint, status)
    nd, ns, nl, nn, ne = (take() for _ in range(5))
    check(nn and 12*nd+5*ns+4*(nl+nn+ne) <= len(rows)-pos)
    leaves = tuple(leaf() for _ in range(nl))
    nodes = tuple(node(i) for i in range(nn))
    problems = tuple(diagnostic() for _ in range(ne))
    decls = tuple(declaration() for _ in range(nd))
    sites = tuple(site() for _ in range(ns))
    check(pos == len(rows))
    offset = 0
    for token in leaves:
        check(token.span.start == offset)
        offset = token.span.end
    check(offset == len(source))
    return Tree(source, leaves, nodes, problems, decls, sites, paint)


def table(query, source):
    # Start with a short buffer for normal edits. A failed write never
    # publishes a prefix. Retry once up to the full four MiB wire budget.
    size = min(MAX_WORDS, max(512, (len(source)+1)*(6 if query == "analyze" else 1)))
    while True:
        buffer = bytearray(8*size)
        count = engine().call(query, source, buffer)
        check(0 <= count <= size)
        if count or size == MAX_WORDS or not source:
            return memoryview(buffer).cast("Q")[:count]
        size = MAX_WORDS


def parse(source, *, decorate=True):
    if isinstance(source, str):
        source = source.encode("utf-8")
    if type(source) is not bytes:
        raise TypeError("expected immutable source")
    if len(source) > MAX_SOURCE:
        return decode(source, (10,))
    source.decode("utf-8")
    rows = table("analyze", source)
    paint = ()
    if decorate:
        words = table("decorate", source)
        if len(words):
            paint = tuple(highlights(source, words))
    return decode(source, rows or (16,), paint)

"""Translate checked UTF-8 token ranges into a strict DOM snapshot."""
from dataclasses import replace
from html import unescape
from struct import Struct

from lumen_dom import Document, HEADER, Invalid, MAX_NODES, Row, _exchange

COUNT = Struct("<Q")
EVENT = Struct("<5Q")
LIMIT = 65536
MAX_INPUT = 4 << 20
OPEN, CLOSE, SINGLE, ATTRIBUTE, TEXT, RAW = range(1, 7)
VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())


def _event_ranges(data):
    if type(data) is not bytes or len(data) > MAX_INPUT or b"\0" in data:
        raise Invalid()
    if not data:
        return
    try:
        data.decode()
    except UnicodeError:
        raise Invalid() from None
    capacity = min(LIMIT, len(data)+1)
    packet = HEADER.pack(4, len(data), capacity, 1)+data
    reply = _exchange(packet, COUNT.size+capacity*EVENT.size, variable=True)
    if len(reply) < COUNT.size:
        raise Invalid()
    count, = COUNT.unpack_from(reply)
    if count > capacity or len(reply) != COUNT.size+count*EVENT.size:
        raise Invalid()
    # Treat the response as untrusted. Each input byte can belong to at
    # most one range, even on a worker returning many large text events.
    end = 0
    for op, a, b, c, d in EVENT.iter_unpack(memoryview(reply)[COUNT.size:]):
        if not OPEN <= op <= RAW or not end <= a <= b <= len(data):
            raise Invalid()
        if op not in (TEXT, RAW) and not 1 <= b-a <= 128:
            raise Invalid()
        if op == ATTRIBUTE:
            if not b <= c <= d <= len(data):
                raise Invalid()
            end = d
        else:
            if c or d:
                raise Invalid()
            end = b
        yield op, a, b, c, d


def tokens(data):
    try:
        for op, a, b, c, d in _event_ranges(data):
            if op in (TEXT, RAW):
                value = data[a:b].decode()
                yield op, "", unescape(value) if op == TEXT else value
            else:
                yield op, data[a:b].decode("ascii").lower(), unescape(data[c:d].decode())
    except UnicodeError:
        raise Invalid() from None


PARAGRAPH_END = frozenset(("address article aside blockquote details div dl fieldset figcaption "
                           "figure footer form h1 h2 h3 h4 h5 h6 header hgroup hr main menu nav ol "
                           "p pre search section table ul").split())
OMIT = {
    "p": PARAGRAPH_END, "li": {"li"}, "dt": {"dt", "dd"}, "dd": {"dt", "dd"},
    "rt": {"rt", "rp"}, "rp": {"rt", "rp"}, "option": {"option", "optgroup", "hr"},
    "optgroup": {"optgroup"}, "thead": {"tbody", "tfoot"}, "tbody": {"tbody", "tfoot"},
    "tr": {"tr", "tbody", "tfoot"}, "td": {"td", "th", "tr", "tbody", "tfoot"},
    "th": {"td", "th", "tr", "tbody", "tfoot"}, "head": {"body"},
}
# The end tag may be omitted when no content remains in the parent.
FINAL = frozenset("li dd rt rp option optgroup tbody tfoot tr td th head body html plaintext".split())
TABLE_GROUP = frozenset("table thead tbody tfoot tr colgroup".split())


def finish(rows, stack, closing=""):
    while len(stack) > 1:
        top = rows[stack[-1]-1].tag
        if top == closing:
            break
        if top == "p":
            parent = rows[stack[-2]-1].tag
            if parent in ("a", "audio", "del", "ins", "map", "noscript", "video") or "-" in parent:
                break
        elif top not in FINAL:
            break
        stack.pop()


def parse(data):
    """Balanced markup, common optional end tags, no script execution."""
    if type(data) is not bytes:
        raise Invalid()
    rows = [Row(0, "document")]
    stack = [1]
    owner = 0
    opaque = False
    for op, name, value in tokens(data.removeprefix(b"\xef\xbb\xbf")):
        if op == ATTRIBUTE:
            if not owner:
                raise Invalid()
            old = rows[owner-1]
            if any(k == name for k, _ in old.attrs):
                raise Invalid()
            rows[owner-1] = replace(old, attrs=old.attrs+((name, value),))
            continue
        owner = 0
        if opaque:
            if op == CLOSE and name == "iframe":
                opaque = False
            elif op != TEXT or value.strip():
                raise Invalid()
            continue
        if op == CLOSE:
            finish(rows, stack, name)
            if len(stack) <= 1 or rows[stack[-1]-1].tag != name:
                raise Invalid()
            stack.pop()
            continue
        if op in (OPEN, SINGLE):
            while len(stack) > 1 and name in OMIT.get(rows[stack[-1]-1].tag, ()):
                stack.pop()
        if len(rows) >= MAX_NODES or len(stack) >= 64:
            raise Invalid()
        if op in (TEXT, RAW):
            if rows[stack[-1]-1].tag in TABLE_GROUP and value.strip(" \t\r\n\f"):
                # Foster parenting is performed only by the HTML5 guest.
                raise Invalid()
            if value:
                rows.append(Row(stack[-1], "#text", text=value))
            continue
        rows.append(Row(stack[-1], name))
        owner = len(rows)
        if op == OPEN and name not in VOID:
            if name == "iframe":
                opaque = True
            else:
                stack.append(owner)
    finish(rows, stack)
    if len(stack) != 1 or opaque:
        raise Invalid()
    return tuple(rows)


def document(arena, data, media="text/html"):
    if media == "text/html":
        rows = parse(data)
    elif media == "text/plain" and type(data) is bytes and len(data) <= MAX_INPUT:
        rows = (Row(0, "document"), Row(1, "pre"), Row(2, "#text", text=data.decode(errors="replace")))
    else:
        raise Invalid()
    return Document(arena, rows)

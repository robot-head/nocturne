"""Bounded document styles. There are no external stylesheet or asset loads."""
from dataclasses import dataclass
from functools import lru_cache
import re

import tinycss2
from tinycss2.color3 import parse_color

from lumen_dom import Invalid
from lumen_style import Atom, match

INERT = frozenset(("head", "title", "script", "style", "link", "base", "meta", "template",
                   "object", "embed", "noscript", "audio", "video", "source", "track"))
BLOCK = frozenset("document html body article header footer div main section aside nav details summary "
                  "p ul ol li blockquote pre h1 h2 h3 h4 h5 h6 hr figure figcaption address table tr "
                  "td th thead tbody tfoot form fieldset dl dt dd iframe".split())
BOLD = frozenset("b strong h1 h2 h3 h4 h5 h6 th".split())
EDGE = ("top", "right", "bottom", "left")
PROPERTIES = frozenset({
    "display", "color", "background-color", "font-size", "font-weight", "font-family",
    "white-space", "line-height", "text-decoration", "text-align", "border-radius",
    "width", "height", "min-width", "max-width", "gap", "grid-template-columns", "flex-grow",
    "flex-direction", "padding", "margin", *("padding-"+x for x in EDGE), *("margin-"+x for x in EDGE),
})
SIZE = re.compile(r"([0-9]{1,5}(?:\.[0-9]{1,4})?|\.[0-9]{1,4})(px|em|rem|%)?")
MAX_STYLE = 256 << 10
MAX_RULES = 512
MAX_WORK = 2_000_000
MAX_BOX = 16384
ZERO = (0, 0, 0, 0)


@dataclass(frozen=True)
class Style:
    display: str = "block"
    color: str = "243142ff"
    background: str = ""
    size: int = 16
    line: int = 24
    bold: bool = False
    mono: bool = False
    underline: bool = False
    preserve: bool = False
    align: str = "left"
    margin: tuple = ZERO
    padding: tuple = ZERO
    radius: int = 0
    width: str = ""
    height: str = ""
    minimum: str = ""
    maximum: str = ""
    gap: int = 0
    columns: int = 1
    grow: int = 0
    vertical: bool = False


def chain(selector):
    """Return (atom, relation-to-left) pairs for descendant and child chains."""
    s = re.sub(r"\s*>\s*", ">", selector.strip())
    s = re.sub(r"\s+", " ", s)
    terms = re.split(r"([ >])", s)
    if len(terms) > 7:
        return ()
    result = []
    for i in range(0, len(terms), 2):
        token = terms[i]
        atom = Atom.parse(token)
        if atom is None:
            return ()
        result.append((atom, terms[i-1] if i else ""))
    return tuple(result)


def priority(path):
    return tuple(sum(x) for x in zip(*(atom.score for atom, _ in path)))


def _expand(name, value):
    if name not in ("padding", "margin"):
        yield name, value
        return
    words = value.split()
    if not 1 <= len(words) <= 4:
        return
    values = tuple(words[i] for i in ((0, 0, 0, 0), (0, 1, 0, 1),
                                      (0, 1, 2, 1), (0, 1, 2, 3))[len(words)-1])
    yield from ((name+"-"+key, v) for key, v in zip(EDGE, values))


def declarations(content):
    normal, important = {}, {}
    for decl in tinycss2.parse_declaration_list(content, skip_comments=True, skip_whitespace=True):
        if decl.type != "declaration":
            continue
        key = {"background": "background-color", "flex": "flex-grow"}.get(decl.lower_name, decl.lower_name)
        if key not in PROPERTIES:
            continue
        value = tinycss2.serialize(decl.value).strip().lower()
        if not value or len(value) > 256 or "url(" in value:
            continue
        for prop, v in _expand(key, value):
            (important if decl.important else normal)[prop] = v
    return normal, important


def _sheet(text, width):
    for rule in tinycss2.parse_stylesheet(text, skip_comments=True, skip_whitespace=True):
        if rule.type == "qualified-rule":
            yield rule
        elif rule.type == "at-rule" and rule.lower_at_keyword == "media" and rule.content:
            condition = tinycss2.serialize(rule.prelude).strip().lower()
            query = re.fullmatch(r"(?:screen\s+and\s+)?\(\s*(max|min)-width\s*:\s*([0-9]{1,5})px\s*\)",
                                 condition)
            if not query:
                continue
            threshold = int(query[2])
            active = width <= threshold if query[1] == "max" else width >= threshold
            if active:
                for nested in tinycss2.parse_rule_list(rule.content, skip_comments=True, skip_whitespace=True):
                    if nested.type == "qualified-rule":
                        yield nested


def sheets(snapshot, width):
    rules, inline = [], {}
    budget = MAX_STYLE
    for i, row in enumerate(snapshot.rows):
        if row.tag == "style":
            text = snapshot.text(snapshot.ref(i+1))
            budget -= len(text.encode())
            if budget < 0:
                raise Invalid()
            for rule in _sheet(text, width):
                props = declarations(rule.content)
                for selector in tinycss2.serialize(rule.prelude).split(","):
                    path = chain(selector)
                    if path:
                        if len(rules) >= MAX_RULES:
                            raise Invalid()
                        rules.append((path, props))
        value = row.attr("style")
        if value:
            budget -= len(value.encode())
            if budget < 0:
                raise Invalid()
            inline[i] = declarations(value)
    return rules, inline


def _matches(path, hits, rows):
    mask = hits[path[0][0]]
    for atom, relation in path[1:]:
        direct = relation == ">"
        ancestors = bytearray(len(rows)+1)
        allowed = bytearray((len(rows)+7)//8)
        src = mask.to_bytes(len(allowed), "little")
        for i, row in enumerate(rows):
            match_here = src[i//8] & (1 << (i % 8))
            above = ancestors[row.parent]
            ancestors[i+1] = bool(match_here or above and not direct)
            if above:
                allowed[i//8] |= 1 << (i % 8)
        mask = hits[atom] & int.from_bytes(allowed, "little")
    return mask


def _values(snapshot, width):
    rules, inline = sheets(snapshot, width)
    rows = snapshot.rows
    atoms = dict.fromkeys(a for path, _ in rules for a, _ in path)
    hits = match(rows, atoms)
    budget = MAX_WORK
    computed = [{} for _ in rows]
    sorted_rules = sorted(rules, key=lambda r: priority(r[0]))
    resolved = []
    for path, pair in sorted_rules:
        budget -= len(rows)*len(path)
        if budget < 0:
            raise Invalid()
        mask = _matches(path, hits, rows)
        budget -= mask.bit_count()*sum(map(len, pair))
        if budget < 0:
            raise Invalid()
        resolved.append((mask.to_bytes((len(rows)+7)//8, "little"), pair))
    for phase in (0, 1):
        for bits, pair in resolved:
            if not pair[phase]:
                continue
            for byte, mask in enumerate(bits):
                while mask:
                    lane = (mask & -mask).bit_length()-1
                    computed[byte*8+lane].update(pair[phase])
                    mask &= mask-1
        for i, pair in inline.items():
            computed[i].update(pair[phase])
    return computed


@lru_cache(maxsize=1024)
def color(value, fallback):
    try:
        rgba = parse_color(value)
        if rgba and rgba != "currentColor":
            return "".join(f"{max(0, min(255, round(x*255))):02x}" for x in rgba)
    except (ValueError, OverflowError):
        pass
    return fallback


def pixels(value, em, reference=0, default=0):
    m = SIZE.fullmatch(value)
    if not m:
        return default
    number, unit = m.groups()
    scale = {"px": 1, "em": em, "rem": 16, "%": reference/100, None: 1}[unit]
    return min(MAX_BOX, round(float(number)*scale))


def _columns(value):
    repeated = re.fullmatch(r"repeat\(\s*([1-9][0-9]?)\s*,\s*1fr\s*\)", value)
    if repeated:
        return int(repeated[1])
    if re.fullmatch(r"1fr(?:\s+1fr){0,63}", value):
        return len(value.split())
    return 1


def _style(row, parent, data):
    t = row.tag
    if t == "#text":
        return Style(display="inline", color=parent.color, size=parent.size, line=parent.line, bold=parent.bold,
                     mono=parent.mono, underline=parent.underline, preserve=parent.preserve, align=parent.align)
    display = data.get("display", "")
    if display not in ("flex", "grid", "none", "inline", "block"):
        display = "block" if t in BLOCK else "inline"
    if t in INERT or any(k == "hidden" for k, _ in row.attrs):
        display = "none"
    base = {"h1": 32, "h2": 26, "h3": 21, "h4": 18, "small": 13, "code": 14, "pre": 14}.get(t, parent.size)
    size = max(8, min(128, pixels(data.get("font-size", ""), parent.size, parent.size, base)))
    line = parent.line if size == parent.size else round(size*1.45)
    height = data.get("line-height", "")
    if SIZE.fullmatch(height):
        line = pixels(height, size, size) if not height[-1].isdigit() else round(size*float(height))
    line = max(size, min(line, 512))
    weight = data.get("font-weight")
    bold = parent.bold or t in BOLD
    if weight in ("normal", "bold") or weight and re.fullmatch("[1-9]00", weight):
        bold = weight == "bold" or weight.isdigit() and int(weight) >= 600
    mono = parent.mono or t in ("code", "pre", "kbd", "samp")
    if "font-family" in data:
        mono = "monospace" in data["font-family"]
    padding = (12,)*4 if t == "pre" else (8,)*4 if t == "body" else ZERO
    margin = (10, 0, 10, 0) if t in ("p", "pre", "ul", "ol", "hr") or t in BOLD and t in BLOCK else ZERO
    def edges(name, defaults):
        return tuple(pixels(data.get(name+"-"+side, ""), size, size, fallback)
                     for side, fallback in zip(EDGE, defaults))
    ink = "155eadff" if t == "a" else parent.color
    bg = {"pre": "edf2f6ff", "hr": "c6d0d9ff"}.get(t, "")
    align = data.get("text-align", parent.align)
    whitespace = data.get("white-space")
    grow = data.get("flex-grow", "0").split()[0]
    return Style(display=display, color=color(data.get("color", ""), ink),
                 background=color(data.get("background-color", ""), bg), size=size, line=line,
                 bold=bold, mono=mono, preserve=(whitespace in ("pre", "pre-wrap") if whitespace
                                               else parent.preserve or t == "pre"),
                 underline=(data["text-decoration"] == "underline" if "text-decoration" in data
                            else parent.underline or t == "a"),
                 align=align if align in ("left", "center", "right") else "left",
                 padding=edges("padding", padding), margin=edges("margin", margin),
                 radius=pixels(data.get("border-radius", ""), size),
                 width=data.get("width", row.attr("width")), height=data.get("height", row.attr("height")),
                 minimum=data.get("min-width", ""), maximum=data.get("max-width", ""),
                 gap=pixels(data.get("gap", ""), size), columns=_columns(data.get("grid-template-columns", "")),
                 grow=int(grow) if re.fullmatch("[0-9]{1,4}", grow) else 0,
                 vertical=data.get("flex-direction") == "column")


def compute(snapshot, width=1024):
    try:
        data = _values(snapshot, width)
        styles = []
        for row, properties in zip(snapshot.rows, data, strict=True):
            parent = styles[row.parent-1] if row.parent else Style()
            styles.append(_style(row, parent, {} if not row.parent else properties))
        return tuple(styles)
    except (RecursionError, OverflowError) as exc:
        raise Invalid() from exc

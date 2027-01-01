"""Block, inline, equal-track grid and flex flows recorded into a Vello scene."""
from dataclasses import dataclass
from functools import lru_cache
import re
import unicodedata

from fontTools.ttLib import TTFont

from glass_art import emblem
from glass_manager import Rect
from glass_render import DEFAULT_FONTS
from lumen_css import compute, pixels
from lumen_dom import Invalid
from lumen_reflow import Boxes
from lumen_style import tracks
from lumen_type import Shaper, measure, positions

BUDGET = 65536
MAX_VISIBLE = 3072
MAX_TEXT = 65536
BLANK = (0, 0, 0, 0)


@lru_cache(maxsize=3)
def metrics(index):
    # Only the three trusted fonts used by the display server are admitted.
    with TTFont(DEFAULT_FONTS[index], lazy=True) as font:
        widths = font["hmtx"].metrics
        scale = font["head"].unitsPerEm
        default = widths[font.getGlyphOrder()[0]][0]
        table = {char: widths[glyph][0] for char, glyph in font.getBestCmap().items()}
    return table, default, scale


def face(style):
    return 2 if style.mono else int(style.bold)


def advance(value, size, font=0):
    widths, missing, units = metrics(font)
    return sum(widths.get(ord(c), missing) for c in value)*size/units


def printable(text):
    return "".join(c if c in "\r\n\t" or unicodedata.category(c) not in {"Cc", "Cf", "Cs"}
                   else "\ufffd" for c in text)


@dataclass(frozen=True)
class Fragment:
    slot: int
    box: Rect
    paint: str
    radius: int = 0
    value: str = ""
    anchor: int = 0
    mark: bool = False
    raster: bool = False
    glyphs: tuple = ()


@dataclass(frozen=True)
class Placeholder:
    slot: int
    box: Rect
    url: str


class Line:
    """Inline fragments share a line box and collapse whitespace across runs."""
    def __init__(self, flow, x, y, width, style):
        self.flow, self.x, self.y, self.width = flow, x, y, width
        self.style = style
        self.items = []
        self.space = False
        self.used = 0.0

    def flush(self, force=False):
        if self.items:
            height = max(self.flow.styles[i-1].line for i, *_ in self.items)
            spare = max(0, self.width-self.used)
            shift = spare if self.style.align == "right" else spare/2 if self.style.align == "center" else 0
            for i, start, end, chunks, anchor, shaped in self.items:
                style = self.flow.styles[i-1]
                box = Rect(self.x+round(start+shift), self.y, max(1, round(end-start)), height)
                self.flow.include(i, box)
                self.flow.record(Fragment(i, box, style.color, value="".join(chunks), anchor=anchor,
                                          glyphs=positions(shaped, style.size)))
            self.y += height
        elif force:
            self.y += self.style.line
        self.items.clear()
        self.used = 0.0
        self.space = False

    def run(self, slot, text, width, anchor, shaped=()):
        if self.items and self.items[-1][0] == slot and self.items[-1][4] == anchor:
            self.items[-1][2] += width
            self.items[-1][3].append(text)
            self.items[-1][5].extend(shaped)
        elif text:
            self.items.append([slot, self.used, self.used+width, [text], anchor, list(shaped)])
        self.used += width

    def text(self, slot, text, anchor):
        style = self.flow.styles[slot-1]
        font = face(style)
        for token in re.finditer(r"\r\n|\n|\r|[^\S\r\n]+|\S+", printable(text)):
            word = token.group()
            if word.isspace():
                if not style.preserve:
                    self.space = bool(self.items)
                    continue
                if word in ("\r", "\n", "\r\n"):
                    self.flush(True)
                    continue
                word = word.expandtabs(4)
            prefix = " " if self.space and self.items else ""
            shaper = self.flow.shaper
            if shaper:
                before = shaper.word(font, prefix)
                parts = shaper.word(font, word)
                extra = measure(before, style.size)
                width = measure(parts, style.size)
            else:
                before, parts = (), ()
                extra = advance(prefix, style.size, font)
                width = advance(word, style.size, font)
            if self.used+extra+width > self.width and self.items:
                self.flush()
                prefix, extra, before = "", 0, ()
            self.space = False
            if width <= self.width:
                self.run(slot, prefix+word, extra+width, anchor, before+parts)
            elif shaper:
                for part in parts:
                    step = part.units*style.size/1024
                    if self.used and self.used+step > self.width:
                        self.flush()
                    self.run(slot, part.value, step, anchor, (part,))
            else:
                for char in word:
                    step = advance(char, style.size, font)
                    if self.used and self.used+step > self.width:
                        self.flush()
                    self.run(slot, char, step, anchor)


class Flow:
    def __init__(self, head, styles, width, images=None, shaper=None):
        self.shaper = shaper
        self.images = images or {}
        self.head, self.styles = head, styles
        self.geometry = [BLANK]*len(head.rows)
        self.fragments, self.frames = [], []
        self.height = self.block(1, 0, 0, width, 0)
        for i in range(len(head.rows)-1, 0, -1):
            parent = head.rows[i].parent
            if self.styles[parent-1].display == "inline" and self.geometry[i] != BLANK:
                self.include(parent, Rect(*self.geometry[i]))

    def record(self, draw):
        if len(self.fragments) >= BUDGET:
            raise Invalid()
        self.fragments.append(draw)
        return len(self.fragments)-1

    def include(self, i, box):
        a, b, w, h = self.geometry[i-1]
        x, y = (min(a, box.x), min(b, box.y)) if w and h else (box.x, box.y)
        self.geometry[i-1] = (x, y, max(a+w, box.x+box.w)-x, max(b+h, box.y+box.h)-y)

    def children(self, i):
        for ref in self.head.children(self.head.ref(i)):
            if self.styles[ref.slot-1].display != "none":
                yield ref.slot

    def anchor(self, i, prior):
        row = self.head.rows[i-1]
        return i if row.tag == "a" and row.attr("href") else prior

    def inline(self, line, i, anchor):
        row = self.head.rows[i-1]
        anchor = self.anchor(i, anchor)
        if row.tag == "#text":
            line.text(i, row.text, anchor)
        elif row.tag == "br":
            line.flush(True)
        elif row.tag == "img" and i not in self.images:
            line.text(i, row.attr("alt", "[image]"), anchor)
        elif row.tag in ("input", "button") and row.attr("type") != "password":
            line.text(i, row.attr("placeholder", row.attr("value")), anchor)
        elif i in self.images or row.tag == "iframe" or self.styles[i-1].display != "inline":
            line.flush()
            line.y += self.block(i, line.x, line.y, line.width, anchor)
        else:
            for child in self.children(i):
                self.inline(line, child, anchor)

    def distribute(self, slots, x, y, width, style, anchor):
        if not slots:
            return 0
        columns = style.columns if style.display == "grid" else 0
        items = []
        for slot in slots:
            st = self.styles[slot-1]
            minimum = pixels(st.minimum, st.size, width)
            base = max(minimum, pixels(st.width, st.size, width, 0))
            grow = st.grow if base or st.grow else 1
            items.append((base, grow, minimum))
        positions = tracks(items, width, style.gap, columns)
        top, used = y, 0
        for j, (slot, (offset, allocated)) in enumerate(zip(slots, positions, strict=True)):
            if columns and j and j % columns == 0:
                top += used+style.gap
                used = 0
            allocated = min(allocated, width-offset)
            if allocated > 0:
                used = max(used, self.block(slot, x+offset, top, allocated, anchor, forced=True))
        return top+used-y

    def block(self, i, left, top, capacity, anchor, *, forced=False):
        row = self.head.rows[i-1]
        st = self.styles[i-1]
        anchor = self.anchor(i, anchor)
        mt, mr, mb, ml = st.margin
        pt, pr, pb, pl = st.padding
        available = max(0, capacity-ml-mr)
        width = available if forced else pixels(st.width, st.size, available, available)
        width = min(available, max(width, pixels(st.minimum, st.size, available)),
                    pixels(st.maximum, st.size, available, available))
        if not width:
            return mt+mb
        x, y = left+ml, top+mt
        inner = max(1, width-pr-pl)
        content_x, content_y = x+min(width-1, pl), y+pt
        paint = self.record(None) if st.background or anchor else None
        if row.tag == "iframe":
            height = max(1, min(4096, pixels(st.height, st.size, default=180)))
            self.frames.append(Placeholder(i, Rect(x, y, width, height), row.attr("src")))
        elif i in self.images:
            frame = self.images[i]
            height = max(1, min(4096, pixels(st.height, st.size,
                               default=round(width*frame.height/frame.width))))
            alt = row.attr("alt", "[image]")
            self.record(Fragment(i, Rect(x, y, width, height), "", value=alt, anchor=anchor, raster=True))
        elif row.tag == "img" and row.attr("src") == "lumen:emblem":
            height = min(width, pixels(st.height, st.size, default=width))
            self.record(Fragment(i, Rect(x, y, width, height), "", anchor=anchor, mark=True))
        elif row.tag == "hr":
            height = max(1, pixels(st.height, st.size, default=1))
        else:
            children = tuple(self.children(i))
            if st.display in ("grid", "flex") and not st.vertical:
                children = [k for k in children if self.head.rows[k-1].kind != 2
                            or self.head.rows[k-1].text.strip()]
                used = self.distribute(children, content_x, content_y, inner, st, anchor)
            else:
                line = Line(self, content_x, content_y, inner, st)
                if row.kind == 2:
                    line.text(i, row.text, anchor)
                elif row.tag == "img":
                    line.text(i, row.attr("alt", "[image]"), anchor)
                else:
                    if row.tag == "li":
                        line.text(i, "• ", anchor)
                    for child in children:
                        if st.display == "flex" and st.vertical:
                            if self.head.rows[child-1].kind == 2 and not self.head.rows[child-1].text.strip():
                                continue
                            if line.y > content_y:
                                line.y += st.gap
                            line.y += self.block(child, content_x, line.y, inner, anchor)
                        else:
                            self.inline(line, child, anchor)
                line.flush()
                used = line.y-content_y
            height = max(used+pt+pb, pixels(st.height, st.size))
        self.geometry[i-1] = (x, y, width, height)
        if paint is not None:
            self.fragments[paint] = Fragment(i, Rect(x, y, width, height), st.background, st.radius,
                                             anchor=anchor)
        return mt+height+mb


class Page:
    """The frame owner can inspect its own fragments and placeholder rectangles."""
    def __init__(self, doc, width, *, images=None, media=None, budget=None):
        self.media, self.runs = media, {}
        self.images = dict(images or {})
        self.doc = doc
        self.head = None
        self.width = 0
        self.boxes = Boxes()
        self.reflow(width, budget=budget)

    def close(self):
        self.runs.clear()
        self.doc.close()

    def reflow(self, width, *, budget=None):
        if type(width) is not int or not 1 <= width <= 16384:
            raise Invalid()
        head = self.doc.head
        if self.head is head and self.width == width:
            return 0
        if head is not self.head:
            self.responsive = any(row.tag == "style" and "@media" in head.text(head.ref(i+1)).lower()
                                  for i, row in enumerate(head.rows))
        styles = self.styles if head is self.head and not self.responsive else compute(head, width)
        # A new DOM generation cannot inherit decoded bytes by slot number.
        fresh = self.head is not None and head is not self.head
        images = {} if fresh else self.images
        shaper = Shaper(self.media, budget, None if fresh else self.runs) if self.media else None
        result = Flow(head, styles, width, images, shaper)
        dirty = self.boxes.publish(head, result.geometry)
        self.images = images
        self.runs = shaper.cache if shaper else {}
        self.head, self.width, self.styles = head, width, styles
        self.height = result.height
        self.fragments = tuple(result.fragments)
        self.frames = tuple(result.frames)
        self.background = next((style.background for row, style in zip(head.rows, styles)
                                if row.tag == "body" and style.background), "ffffff")
        self.title = ""
        for i, row in enumerate(head.rows):
            if row.tag == "title":
                self.title = " ".join(printable(head.text(head.ref(i+1))).split())[:256]
                break
        return dirty

    def href(self, x, y):
        for piece in reversed(self.fragments):
            if piece.anchor and piece.box.has(x, y):
                return self.head.rows[piece.anchor-1].attr("href")
        return ""

    def anchor_y(self, name):
        for i, row in enumerate(self.head.rows):
            if name and row.attr("id") == name:
                return self.boxes.read(self.head.ref(i+1))[1]
        return 0

    def text(self):
        result, last = [], None
        for piece in self.fragments:
            if not piece.value:
                continue
            if last and (piece.box.y != last.y or piece.box.x > last.x+last.w+2):
                result.append("\n")
            result.append(piece.value)
            last = piece.box
        return "".join(result)

    def paint(self, scene, view, scroll=0):
        """Pass through visible Vello commands only. No offscreen page bitmap."""
        if type(scroll) is not int or scroll < 0 or view.w <= 0 or view.h <= 0:
            raise Invalid()
        draws, text = MAX_VISIBLE, MAX_TEXT
        with scene.clip(view.x, view.y, view.w, view.h):
            scene.rect(view.x, view.y, view.w, view.h, self.background)
            for piece in self.fragments:
                r = piece.box
                if not r.w or not r.h or r.y >= scroll+view.h or r.y+r.h <= scroll or r.x >= view.w:
                    continue
                x, y = view.x+r.x, view.y+r.y-scroll
                if piece.raster:
                    draws -= 1
                    if draws < 0:
                        raise Invalid()
                    scene.image(x, y, self.images[piece.slot].packet, width=r.w, height=r.h)
                elif piece.mark:
                    draws -= 200
                    if draws < 0:
                        raise Invalid()
                    emblem(scene, x+(r.w-r.h)/2, y, r.h, "122536")
                elif piece.value:
                    text -= len(piece.value.encode())
                    draws -= 2
                    if text < 0 or draws < 0:
                        raise Invalid()
                    style = self.styles[piece.slot-1]
                    baseline = y+(r.h-style.size)/2+style.size*0.89
                    if piece.glyphs:
                        scene.glyphs(x, baseline, piece.glyphs, piece.paint, size=style.size, font=face(style))
                    else:
                        scene.label(x, baseline, piece.value, piece.paint, size=style.size, font=face(style))
                    if style.underline:
                        scene.rect(x, baseline+1.5, r.w, max(1, style.size/18), piece.paint)
                elif piece.paint:
                    draws -= 1
                    if draws < 0:
                        raise Invalid()
                    top = max(view.y, y)
                    bottom = min(view.y+view.h, y+r.h)
                    radius = min(piece.radius, r.w/2, r.h/2)
                    if top != y or bottom != y+r.h:
                        radius = 0
                    scene.rect(x, top, min(view.w-r.x, r.w), bottom-top, piece.paint, radius)

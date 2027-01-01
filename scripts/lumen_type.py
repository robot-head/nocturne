"""Checked horizontal HarfBuzz clusters for one Lumen document generation."""
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from itertools import groupby
import unicodedata

from fontTools.ttLib import TTFont

from glass_render import DEFAULT_FONTS, MAX_GLYPHS
from lumen_dom import Invalid
from wasm_plan import Refused

MAX_WORDS = 1024


@lru_cache(maxsize=3)
def display_face(index):
    # Neither the path nor the glyph namespace comes from the document.
    face = DEFAULT_FONTS[index].read_bytes()
    with TTFont(BytesIO(face), lazy=True) as data:
        return face, data["maxp"].numGlyphs


@dataclass(frozen=True, slots=True)
class Cluster:
    value: str
    units: int
    glyphs: tuple
    rtl: bool


def clusters(word, glyphs):
    """Retain guest order within a cluster, restoring source order between clusters."""
    data = word.encode()
    groups = [(k, tuple(v)) for k, v in groupby(glyphs, key=lambda g: g.cluster)]
    rtl = groups[0][0] != 0
    if rtl:
        groups.reverse()
    elif len(groups) == 1:
        rtl = unicodedata.bidirectional(word[0]) in ("R", "AL")
    result = []
    for i, (start, members) in enumerate(groups):
        stop = groups[i+1][0] if i+1 < len(groups) else len(data)
        value = data[start:stop].decode()
        result.append(Cluster(value, sum(g.dx for g in members), members, rtl))
    return tuple(result)


def measure(items, size):
    return sum(part.units for part in items)*size/1024


def positions(items, size):
    """Project logical clusters into screen space after wrapping the line."""
    if not items:
        return ()
    # Keep single-direction RTL phrases in visual order across spaces.
    # Mixed-script paragraphs would require a full bidi algorithm.
    if all(c.rtl or c.value.isspace() for c in items):
        visual = reversed(items)
    else:
        visual = (part for rtl, group in groupby(items, key=lambda c: c.rtl)
                  for part in (reversed(list(group)) if rtl else group))
    out = []
    x = 0
    for part in visual:
        for g in part.glyphs:
            # The guest's Y axis points up, the screen's points down.
            out.append((g.index, (x+g.x)*size/1024, -g.y*size/1024))
            x += g.dx
    if len(out) > 16384:
        raise Invalid()
    return tuple(out)


class Shaper:
    """A reflow charges repeated output too. No text cache crosses an origin."""
    def __init__(self, media, budget=None, prior=None):
        self.media = media
        self.budget = budget
        self.prior = prior or {}
        self.cache = {}
        self.left = MAX_GLYPHS

    def word(self, font, text):
        if not text:
            return ()
        if len(text) > 65536:
            raise Invalid()
        key = font, text
        if key not in self.cache:
            if len(self.cache) >= MAX_WORDS:
                raise Invalid()
            if key in self.prior:
                self.cache[key] = self.prior[key]
            else:
                if self.budget:
                    self.budget.check()
                    if self.budget.shapes <= 0:
                        raise Invalid()
                    self.budget.shapes -= 1
                face, count = display_face(font)
                try:
                    run = self.media.shape(face, text, count=count)
                except Refused:
                    raise Invalid() from None
                self.cache[key] = (len(run), clusters(text, run))
        count, result = self.cache[key]
        self.left -= count
        if self.left < 0:
            raise Invalid()
        if self.budget:
            self.budget.glyphs -= count
            if self.budget.glyphs < 0:
                raise Invalid()
        return result

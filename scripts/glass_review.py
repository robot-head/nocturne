"""Trusted, paginated Oxbow review. A keyboard gesture can spend one scanned plan."""
from dataclasses import dataclass
import json
import os

from atelier_review import Action
from cartograph_rename import Rename
from glass_art import MOON, TEAL
from glass_chrome import GREEN, MUTED, RED, RULE, TEXT, VIOLET, WARM, cell, inset, label, mono
from glass_manager import Rect
from wallet import Right


@dataclass(frozen=True, slots=True)
class Page:
    action: Action
    index: int
    count: int


def quoted(s):
    # ASCII escapes preserve controls, bidi marks and trailing whitespace
    # without giving the change any influence over the trusted chrome.
    return json.dumps(s, ensure_ascii=True)


def lines(review):
    yield "DIR", "Oxbow  "+quoted(review.directory), MUTED
    names = [right.name.lower() for right in Right if review.action.required & right]
    yield "CAP", "cwd  "+" + ".join(names)+"    No new grants", WARM
    if isinstance(review, Rename):
        for m in review.moves:
            yield "MOVE", f"Inode {m.inode}    {m.size} bytes", VIOLET
            yield "FROM", quoted(os.fsdecode(m.old)), RED
            yield "TO", quoted(os.fsdecode(m.new)), GREEN
        return
    for file in review.files:
        yield "NEW" if file.create else "FILE", quoted(file.name), VIOLET
        for h in file.hunks:
            yield "@@", f"Line {h.line}    UTF-8 bytes [{h.start}, {h.end})", MUTED
            if h.removed:
                yield "-", quoted(h.removed), RED
            if h.added:
                yield "+", quoted(h.added), GREEN
        for path, name, result in review.tests:
            if path == file.name:
                if result.passed:
                    yield "PASS", name, GREEN
                else:
                    yield "FAIL", name+"  "+result.status+"  "+quoted(result.detail), RED


class Inspector:
    def __init__(self, review):
        self.review = review
        self.size = None
        self.index = 0
        self.seen = set()

    def layout(self, width, height):
        if self.size != (width, height):
            self.size = (width, height)
            self.seen.clear()
            self.index = 0
            self.w = min(width-56, 980)
            columns = int((self.w-117)/cell(14))
            limit = max(1, (height-257)//21)
            rows = []
            for kind, text, color in lines(self.review):
                for i in range(0, len(text), columns):
                    rows.append((kind if i == 0 else "...", text[i:i+columns], color))
            self.pages = [rows[i:i+limit] for i in range(0, len(rows), limit)]
        return Page(self.review.action, self.index, len(self.pages))

    def step(self, key):
        if key in ("pageup", "left"):
            self.index = max(0, self.index-1)
        elif key in ("pagedown", "right"):
            self.index = min(len(self.pages)-1, self.index+1)
        else:
            return False
        return True

    def presented(self, page):
        if page == self.layout(*self.size):
            self.seen.add(page.index)

    def approve(self, seat, focus, page):
        if (page != self.layout(*self.size) or page.index != page.count-1
                or len(self.seen) != page.count):
            raise PermissionError("Review every page before applying these edits")
        return self.review.approve(seat, focus, page.action)

    def paint(self, scene, page):
        if page != self.layout(scene.width, scene.height):
            return False
        rows = self.pages[self.index]
        w, h = self.w, 176+max(len(rows), 6)*21
        x, y = (scene.width-w)//2, (scene.height-h)//2
        scene.rect(0, 0, scene.width, scene.height, "030b17e6")
        inset(scene, Rect(x, y, w, h), "101e2e", TEAL, 16, 2)
        title = ("Cartograph   /   Review batch rename" if isinstance(self.review, Rename)
                 else "Folio   /   Review workspace changes")
        label(scene, x+30, y+37, title, MOON, 20, 1)
        number = f"{self.index+1} / {len(self.pages)}"
        mono(scene, x+w-30-len(number)*cell(14), y+37, number, TEAL)
        info = f"Oxbow {page.action.generation}    {page.action.count} files"
        detail = ("No overwrite" if isinstance(self.review, Rename) else
                  f"{len(self.review.tests)} tests")
        info += f"    {detail}    {page.action.root[:16]}"
        mono(scene, x+31, y+63, info, MUTED, 13)
        scene.rect(x+28, y+81, w-56, 1, RULE)
        for i, (kind, text, color) in enumerate(rows):
            at = y+105+i*21
            if color in (RED, GREEN):
                scene.rect(x+26, at-16, w-52, 21, "402731" if color == RED else "153632", 2)
            mono(scene, x+34, at, kind, color, 13)
            mono(scene, x+80, at, text, color if color != VIOLET else TEXT)
        scene.rect(x+28, y+h-60, w-56, 1, RULE)
        if not self.review.passed:
            message, color = "Tests failed. Apply disabled.", RED
        elif self.index+1 < len(self.pages) or not set(range(self.index)) <= self.seen:
            message, color = "Review all pages to apply", WARM
        else:
            message, color = "Ctrl+Enter   Apply once", TEAL
        mono(scene, x+31, y+h-25, message, color, 13)
        mono(scene, x+w-286, y+h-25, "PgUp / PgDn   Pages    Esc   Drop", MUTED, 12)
        return True

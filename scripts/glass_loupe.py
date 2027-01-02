"""Loupe keeps the decoded page separate from its vector annotation layer."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from subprocess import SubprocessError

from glass_art import MOON, TEAL, circle, icon
import glass_chrome as ui
from glass_grid import fit
from glass_manager import Rect
from glass_terminal import printable
from loupe import Ink, PDF_BYTES, TYPES, decode, read

PENS = (TEAL, "feaf5f", "fe7d91", "aa94ff")
SCALES = (1, 1.5, 2, 3, 4)


class Loupe:
    label, domain, icon, accent = "Loupe", "@nocturne/loupe", "loupe", "fea878"

    def __init__(self):
        self.rev = self.zoom = self.pen = self.dx = self.dy = 0
        self.kind = self.name = self.message = self.error = ""
        self.source = self.path = self.ink = self.frame = None
        self.number = self.pages = self.wanted = 1
        self.width = self.height = 0
        self.box = self.paper = self.pending = self.selected = None
        self.controls = []
        self.mark = False
        self.worker = ThreadPoolExecutor(1, thread_name_prefix="loupe")

    def close(self):
        self.worker.shutdown(wait=True, cancel_futures=True)

    @property
    def note(self):
        return fit(self.name, 30) if self.source else "No document"

    def badge(self):
        if self.source is None:
            return "[file:none]"
        return "[file:ro | ink:"+("rw" if self.path else "session")+"]"

    def version(self):
        return self.rev

    def has_selection(self):
        return False

    def insert(self, text):
        pass

    def source_file(self, path, ink=None):
        self.load(path.name, read(path, PDF_BYTES), ink)

    def load(self, name, data, ink=None):
        kind = TYPES.get(Path(name).suffix.lower())
        if not kind:
            raise ValueError("Use a PDF, NDF1, WebP or AV1 file")
        self.kind, self.name, self.path = kind, printable(name), ink
        self.source = data
        self.pages = self.number = 1
        self.mark = False
        self.ink = self.frame = None
        self.open_page(1)

    def open_page(self, number):
        if self.source is None or not 1 <= number <= self.pages:
            return
        if self.pending is not None:
            self.pending.cancel()
        self.wanted = number
        self.error = ""
        self.frame = self.selected = self.paper = None
        self.dx = self.dy = self.zoom = 0
        self.pending = self.worker.submit(decode, self.kind, self.source, number)
        self.rev += 1

    def poll(self, *, wait=False):
        if not self.pending or not (wait or self.pending.done()):
            return False
        try:
            pages, w, h, packet = self.pending.result()
            if self.ink is None:
                self.ink = Ink(self.source, pages, self.path)
            if self.ink.pages != pages:
                raise ValueError("Page count changed")
            self.number = self.wanted
            self.pages, self.width, self.height, self.frame = pages, w, h, packet
        except (OSError, ValueError, SubprocessError, RuntimeError):
            self.error = "Cannot open page or annotation file"
            if wait:
                raise
        finally:
            self.pending = None
            self.rev += 1
        return True

    def key(self, key, ctrl=False, shift=False):
        if key in ("left", "right", "pageup", "pagedown", "home", "end"):
            number = self.wanted+(-1 if key in ("left", "pageup") else 1)
            if key == "home":
                number = 1
            if key == "end":
                number = self.pages
            if number != self.wanted:
                self.open_page(number)
            return
        if not self.frame:
            return
        if key in ("+", "=", "-", "0"):
            self.zoom = 0 if key == "0" else max(0, min(len(SCALES)-1, self.zoom+(1 if key != "-" else -1)))
            self.dx = self.dy = 0
            self.paper = None
        elif key in ("up", "down"):
            self.scroll(1 if key == "down" else -1)
        elif key in ("h", "l"):
            self.dx += 52 if key == "h" else -52
        elif key == "p":
            self.mark = not self.mark
        elif key == "c":
            self.pen = (self.pen+1) % len(PENS)
        elif key == "escape":
            self.mark = False
            self.selected = None
        elif key == "r":
            self.ink.sync()
        elif key in ("delete", "backspace") and self.selected in self.ink.pins:
            self.ink.remove(self.selected)
            self.selected = None
        self.rev += 1

    def scroll(self, amount):
        if self.zoom:
            self.dy -= amount*42
            self.rev += 1
        elif amount:
            self.open_page(self.wanted+(1 if amount > 0 else -1))

    def pointer(self, phase, x, y, **_):
        if phase != "down":
            return
        for b, key in self.controls:
            if b.has(x, y):
                self.key(key)
                return
        p = self.paper
        if self.frame and p and self.box.has(x, y) and p.has(x, y):
            self.selected = None
            x, y = int(x-p.x), int(y-p.y)
            for key, cx, cy, _ in self.ink.visible(self.number, p.w, p.h):
                if (x-cx)**2+(y-cy)**2 <= 81:
                    self.selected = key
            if not self.selected and self.mark:
                self.selected = self.ink.add(self.number, p.w, p.h, x, y, self.pen)
            self.rev += 1

    def layout(self):
        box = self.box
        scale = min((box.w-16)/self.width, (box.h-16)/self.height)*SCALES[self.zoom]
        w = min(16384, max(1, round(scale*self.width)))
        h = min(16384, max(1, round(scale*self.height)))
        extra_x, extra_y = max(0, (w-box.w+1)//2), max(0, (h-box.h+1)//2)
        self.dx = min(extra_x, max(-extra_x, self.dx))
        self.dy = min(extra_y, max(-extra_y, self.dy))
        return Rect(box.x+(box.w-w)//2+self.dx, box.y+(box.h-h)//2+self.dy, w, h)

    def paint(self, s, r, focus, clock):
        x, y, right = r.x+12, r.y, r.x+r.w-12
        self.controls.clear()
        if not self.source:
            icon(s, "loupe", x+7, y+32, 38, self.accent, 2)
            ui.label(s, x+61, y+46, "Open from Cartograph", MOON, 15, 1)
            ui.label(s, x+61, y+69, "PDF, NDF1, AV1 or WebP", ui.MUTED, 13)
            ui.mono(s, x+61, y+92, "--loupe FILE", self.accent, 13)
            return
        compact = r.w < 452
        for i, (key, title) in enumerate((("left", "<"), ("right", ">"), ("-", "−"), ("+", "+"),
                                           ("0", "Fit"), ("p", "Pin"), ("c", ""))):
            if compact and i == 6:
                break
            b = Rect(x+i*35, y+8, 31, 27)
            self.controls.append((b, key))
            active = self.mark and key == "p"
            s.rect(b.x, b.y, b.w, b.h, "2a4d52" if active else "1d2e3e", 6)
            if title:
                ui.label(s, b.x+15-3.5*len(title), y+26, title, TEAL if active else MOON, 12, 1)
            else:
                circle(s, b.x+15, b.y+13.5, 6, PENS[self.pen])
        page = f"{self.wanted}/{self.pages}"
        if not compact:
            page = f"{self.kind}    {page}    {int(100*SCALES[self.zoom])}%"
        ui.mono(s, right-len(page)*ui.cell(12), y+26, page, ui.MUTED, 12)
        foot = 31 if r.h >= 216 else 0
        box = self.box = Rect(r.x, y+44, r.w, r.h-44-foot)
        s.rect(box.x, box.y, box.w, box.h, "0c141f")
        if not self.frame:
            title = self.error or "Rendering "+self.kind+"…"
            ui.label(s, x+10, box.y+box.h//2, title, ui.RED if self.error else ui.MUTED, 13)
            return
        p = self.paper = self.layout()
        with s.clip(box.x, box.y, box.w, box.h):
            s.image(p.x, p.y, self.frame, width=p.w, height=p.h)
            for key, cx, cy, color in self.ink.visible(self.number, p.w, p.h):
                px, py = p.x+cx, p.y+cy
                circle(s, px, py, 7, ui.INK)
                circle(s, px, py, 5, PENS[color])
                if key == self.selected:
                    circle(s, px, py, 10, ui.INK, stroke=3)
                    circle(s, px, py, 10, MOON, stroke=1.5)
        if foot:
            detail = "P   Pin     C   Color     Del   Remove"
            if r.w >= 680:
                detail += "     H / L   Pan     R   Sync pins"
            ui.label(s, x, box.y+box.h+20, detail, ui.MUTED, 12)
            if r.w >= 550:
                text = f"{self.width} × {self.height}    /    {len(self.ink.pins)} pins"
                ui.mono(s, right-len(text)*ui.cell(11), box.y+box.h+20, text, ui.MUTED, 11)

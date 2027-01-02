"""Keyboard and pointer navigation of a sealed Conduit table."""
from subprocess import SubprocessError

from glass_art import MOON, TEAL
from glass_chrome import FAINT, MUTED, RULE, TEXT, VIOLET, cell, label, mono
from glass_lens import Lens
from glass_manager import Rect
from glass_spine import window
from glass_terminal import printable

ROW = 25
HEAD = 63
FOOT = 35


def fit(text, n):
    if len(text) <= n:
        return text
    return text[:max(0, n-1)]+"…"


class Grid:
    def __init__(self, table, worker, preferences=None):
        self.table, self.worker = table, worker
        self.row = self.col = self.top = self.left = 0
        self.rows = self.cols = 1
        self.width = len(table.layout.names)
        self.lens = None
        self.columns = tuple(range(self.width))
        if preferences is not None and self.width <= 16:
            self.lens = Lens(preferences, table.layout, required=1, modes=2, default=1)
            self._project()
        self.geometry = None
        self.plotting = False
        self.plot_bounds = None
        self.anchor = self.band = None
        self.selected = self.failed = False
        self.visible = True
        self.version = 1

    def _project(self):
        self.columns = tuple(i for i in range(len(self.table.layout.names)) if self.lens.mask >> i & 1)
        self.width = len(self.columns)

    def reshape(self, mode, detail, toggle):
        if self.table.pending or self.table.closed:
            raise ValueError("table unavailable during a change")
        source = self.columns[self.col]
        self.lens.reshape(mode, detail, toggle)
        self._project()
        self.cols = min(self.cols, self.width)
        self.show(True)
        self._move(self.row, self.columns.index(source) if source in self.columns else 0, select=False)

    def show(self, visible):
        self.visible = visible
        self.plotting = False
        self.plot_bounds = self.geometry = None
        self.anchor = self.band = None
        self.selected = False
        self.version += 1

    def selection(self):
        if not self.visible or not self.selected or self.table.closed or self.table.pending:
            return ""
        return printable(str(self.table.value(self.row, self.columns[self.col]))[:4096])

    def _reveal(self):
        self.top = max(0, min(self.table.count-self.rows, self.row,
                              max(self.top, self.row-self.rows+1)))
        self.left = max(0, min(self.width-self.cols, self.col,
                               max(self.left, self.col-self.cols+1)))

    def _move(self, row, col, *, select=True):
        if self.col != col:
            self.plotting = False
            self.plot_bounds = None
            self.anchor = self.band = None
        self.row = min(max(row, 0), self.table.count-1)
        self.col = min(max(col, 0), self.width-1)
        self.selected = select
        self._reveal()
        self.version += 1

    def _sort(self, col):
        if self.table.sort(self.worker, self.columns[col]):
            self.plotting = False
            self.plot_bounds = None
            self.anchor = self.band = None
            self.failed = False
            self._move(0, col, select=False)

    def toggle_plot(self):
        if not self.plotting and not self.table.plot(self.worker, self.columns[self.col]):
            return False
        self.plotting = not self.plotting
        self.geometry = self.plot_bounds = None
        self.anchor = self.band = None
        self.selected = self.failed = False
        self.version += 1
        return True

    def poll(self):
        drawing = self.table.pending and self.table.pending[0] is None
        try:
            if not self.table.poll():
                return False
        except (ValueError, OSError, RuntimeError, SubprocessError):
            self.failed = "Plot unavailable" if drawing else "Sort unavailable"
            self.plotting = False
        if drawing:
            self.geometry = None
            self.version += 1
            return True
        self._move(0, self.col, select=False)
        return True

    def key(self, key):
        if key == "escape" and self.band:
            self.anchor = self.band = None
            self.version += 1
            return True
        if key == "escape" and self.plotting:
            return self.toggle_plot()
        if key == "escape":
            self.show(False)
        elif key == "return":
            self._sort(self.col)
        elif key == "home":
            self._move(0, self.col)
        elif key == "end":
            self._move(self.table.count-1, self.col)
        elif key in ("left", "right"):
            step = 1 if key == "right" else -1
            if self.plotting:
                self._move(self.row+step, self.col)
            else:
                self._move(self.row, self.col+step)
        elif key in ("up", "down", "pageup", "pagedown"):
            step = {"up": -1, "down": 1, "pageup": -self.rows, "pagedown": self.rows}
            self._move(self.row+step[key], self.col)
        else:
            return False
        return True

    def scroll(self, amount):
        self._move(self.row+amount, self.col)

    def pointer(self, phase, x, y):
        if phase in ("move", "up") and self.anchor:
            area, start = self.anchor
            if self.plot_bounds != area:
                self.anchor = self.band = None
            elif abs(y-start) >= 4:
                from glass_brush import Band
                self.band = Band.select(area, start, y)
            else:
                self.band = None
            if phase == "up":
                self.anchor = None
            self.version += 1
            return
        if phase == "down" and self.plot_bounds:
            area = self.plot_bounds
            self.anchor = self.band = None
            if area.back(x, y):
                self.toggle_plot()
            elif (row := area.pick(x, y)) is not None:
                self._move(row, self.col)
                self.anchor = (area, y)
            return
        if phase != "down" or self.geometry is None:
            return
        box, start, stride = self.geometry
        if not box.has(x, y):
            return
        if y < box.y+33:
            if x >= box.x+box.w-(48 if box.w < 270 else 118):
                self.show(False)
            return
        col = self.left+int((x-start)//stride)
        if not self.left <= col < self.left+self.cols or x >= box.x+box.w-12:
            return
        if y < box.y+HEAD:
            self._sort(col)
        else:
            row = self.top+(y-box.y-HEAD)//ROW
            if row < min(self.top+self.rows, self.table.count):
                self._move(row, col)

    def _detail(self, scene, box):
        x, y, w, h = box.x, box.y, box.w, box.h
        view = self.lens.detail if self.lens else 0
        if view == 1 and w >= 505:
            cut = max(254, w*2//3)
            focus = Rect(x+cut, y, w-cut, h)
            box = Rect(x, y, cut-1, h)
        elif view == 2 and h >= 269:
            cut = max(154, h*2//3)
            focus = Rect(x, y+cut, w, h-cut)
            box = Rect(x, y, w, cut-1)
        elif view == 3:
            focus, box = box, None
        else:
            return box
        x, y, w, h = focus.x, focus.y, focus.w, focus.h
        scene.rect(x, y, w, h, "142334")
        with scene.clip(x, y, w, h):
            label(scene, x+16, y+25, f"Record {self.row+1:,}", MOON, 14, 1)
            line = y+55
            capacity = max(1, (h-38)//39)
            first = min(self.width-capacity, self.col) if self.width >= capacity else 0
            for i in range(first, min(first+capacity, self.width)):
                col = self.columns[i]
                title = self.table.layout.names[col]
                value = printable(str(self.table.value(self.row, col))[:4096])
                mono(scene, x+16, line, fit(title, (w-30)//8), TEAL if i == self.col else MUTED, 12)
                mono(scene, x+16, line+17, fit(value, (w-30)//8), MOON, 13)
                line += 39
        return box

    def paint(self, scene, box, active):
        x, y, w, h = box.x, box.y, box.w, box.h
        scene.rect(x, y, w, h, "0c1520")
        self.geometry = self.plot_bounds = None
        if self.plotting and self.table.chart is not None:
            from glass_plot import paint
            self.plot_bounds = paint(scene, box, self.table, self.row, active, band=self.band)
            return
        box = self._detail(scene, box)
        if box is None:
            return
        x, y, w, h = box.x, box.y, box.w, box.h
        if w < 210 or h < HEAD+ROW+FOOT:
            label(scene, x+12, y+22, "Esc  ·  Transcript", TEAL, 12)
            return
        t = self.table
        self.rows = (h-HEAD-FOOT)//ROW
        gutter = max(42, 19+len(str(t.count))*8)
        self.cols = min(self.width, max(1, (w-gutter-12)//134))
        self._reveal()
        stride = (w-gutter-12)/self.cols
        self.geometry = box, x+gutter, stride
        # Frame metadata and a separate header band. No producer-supplied
        # label can determine a hit target, sort indicator or control.
        for i in range(2):
            for j in range(2):
                scene.rect(x+15+8*i, y+11+7*j, 6, 5, TEAL if i == 0 else "548994", 1)
        label(scene, x+41, y+22, f"{t.count:,} row"+("s" if t.count != 1 else ""), MOON, 13, 1)
        if w >= 375:
            info = f"{self.width} columns" if self.width > 1 else "1 column"
            if self.width > self.cols:
                info = f"Columns {self.left+1}–{self.left+self.cols} of {self.width}"
            label(scene, x+139, y+22, info, MUTED, 12)
        if w < 270:
            label(scene, x+w-39, y+22, "Esc", MUTED, 12)
        else:
            label(scene, x+w-110, y+22, "Esc   Transcript", MUTED, 12)
        scene.rect(x, y+33, w, HEAD-33, "172636")
        mono(scene, x+16, y+53, "#", FAINT, 12)
        names = tuple(t.layout.names[i] for i in self.columns)
        for col in range(self.left, self.left+self.cols):
            at = x+gutter+(col-self.left)*stride
            text = fit(names[col], int((stride-32)//cell(12)))
            mono(scene, at+8, y+53, text, TEAL if self.col == col else TEXT, 12)
            if t.sorted_by and t.sorted_by[0] == self.columns[col]:
                mono(scene, at+stride-20, y+53, "↓" if t.sorted_by[1] else "↑", TEAL, 14)
        scene.rect(x+gutter+(self.col-self.left)*stride, y+HEAD-2, stride, 2, TEAL)
        limit = int((stride-18)//cell(13))
        for j, r in enumerate(window(t.count, self.top, self.rows)):
            line = y+HEAD+j*ROW
            if r == self.row or j % 2:
                scene.rect(x, line, w, ROW, "163343" if r == self.row else "101d2b")
            mono(scene, x+gutter-10-len(str(r+1))*cell(12), line+17, str(r+1),
                 TEAL if r == self.row else FAINT, 12)
            for col in range(self.left, self.left+self.cols):
                at = x+gutter+(col-self.left)*stride
                chosen = (r, col) == (self.row, self.col)
                if chosen and active:
                    scene.rect(at, line+1, stride-1, ROW-2, "235265", 3)
                value = t.value(r, self.columns[col])
                is_text = isinstance(value, str)
                text = fit(printable(value[:limit+1]) if is_text else str(value), limit)
                pos = at+8 if is_text else at+stride-10-cell(13)*len(text)
                mono(scene, pos, line+17, text, MOON if chosen else TEXT, 13)
        foot = y+h-FOOT
        if t.count > self.rows:
            extent = foot-(y+HEAD)
            bar = max(12, extent*self.rows/t.count)
            pos = (extent-bar)*self.top/(t.count-self.rows)
            scene.rect(x+w-7, y+HEAD+pos, 3, bar, "486377", 1.5)
        scene.rect(x, foot, w, FOOT, "121f2d")
        scene.rect(x, foot, w, 1, RULE)
        hint = self.failed or "Enter   Sort"
        if t.pending:
            hint = "Plotting…" if t.pending[0] is None else "Sorting…"
        label(scene, x+w-110, foot+22, hint, VIOLET if t.pending or self.failed else TEAL, 12, 1)
        offer = w >= 455 and names[self.col] not in t.layout.text and not t.pending
        if offer:
            label(scene, x+w-209, foot+22, "Ctrl+P   Plot", TEAL, 12, 1)
        mono(scene, x+14, foot+22, fit(names[self.col], min(14, (w-137)//8)), MUTED, 12)
        if w >= 355:
            value = str(t.value(self.row, self.columns[self.col]))
            chars = int((w-(359 if offer else 260))//cell(12))
            mono(scene, x+132, foot+22, fit(printable(value[:chars+1]), chars), MOON, 12)

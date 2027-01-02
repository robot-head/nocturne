"""Cartograph uses one granted Oxbow directory and Prism's tiled directory schema."""
from time import monotonic

from cartograph import Explorer
import glass_chrome as ui
from glass_art import MOON, TEAL, circle, icon, segment
from glass_grid import fit
from glass_lens import LAYOUTS
from glass_manager import Rect
from glass_terminal import printable
from oxbow import DIR
from vesh_plan import DIR_ROWS
from wallet import RO

GOLD = "efbe79"
ROW = 30


def title(raw):
    return printable(raw.decode("utf-8", "backslashreplace"))


class Cartograph:
    label, domain, icon, accent = "Cartograph", "@nocturne/cartograph", "folder", GOLD

    def __init__(self, wallet, preferences, launch):
        self.wallet, self.preferences, self.launch = wallet, preferences, launch
        self.model = None
        self.rev = self.top = self.row = self.next_check = 0
        self.rows = 1
        self.targets = []
        self.minimum = self.brush = self.prefix = None
        self.message = ""

    def open(self):
        if self.model is None and self.wallet.rights & RO == RO:
            self.model = Explorer(self.wallet, self.preferences)
        self.touch()

    @property
    def lens(self):
        return self.model.lens if self.model else None

    @property
    def note(self):
        if not self.model:
            return "No directory granted"
        return f"Oxbow   /   {self.model.source.generation}"

    def badge(self):
        return self.model.wallet.badge() if self.model else "[cwd:none]"

    def version(self):
        return self.rev

    def touch(self, first=False):
        if first:
            self.row = self.top = 0
        self.rev += 1
        self.targets.clear()

    def poll(self):
        m = self.model
        if not m or not m.live or self.brush or self.prefix is not None or monotonic() < self.next_check:
            return False
        self.next_check = monotonic()+0.4
        if m.wallet._cwd.image.generation == m.source.generation:
            return False
        try:
            before = self.current()
            inode = m.source.batch.value(before, "inode") if before is not None else None
            m.refresh()
            self.row = next((i for i, j in enumerate(m.order)
                             if m.source.batch.value(j, "inode") == inode), 0)
        except (ValueError, OSError):
            # A replaced grant must not make its successor visible.
            self.model = None
        self.touch()
        return True

    def current(self):
        m = self.model
        return m.order[self.row] if m and 0 <= self.row < len(m.order) else None

    def has_selection(self):
        return self.current() is not None

    def selection(self, at):
        return title(self.model.path(self.current())) if at == self.rev and self.has_selection() else ""

    def directory(self, at):
        if at != self.rev or not self.has_selection():
            raise PermissionError("Folder selection expired")
        return self.model.directory(self.current())

    def offer_label(self):
        if self.has_selection() and self.model.source.batch.value(self.current(), "mode") & DIR:
            if not self.model.live:
                return "Historical folder   /   No grant"
            return "Drag read-only folder   /   "+self.selection(self.rev)
        return "Drag selected name" if self.has_selection() else "No selection"

    def paste(self, document):
        return False

    def insert(self, text):
        if self.prefix is not None:
            if "/" in text or printable(text) != text or len((self.prefix+text).encode()) > 40:
                raise ValueError("Prefix must fit a single Oxbow filename")
            self.prefix += text
            self.touch()
            return True
        if self.minimum is None or not text.isascii() or not text.isdecimal():
            return False
        value = self.minimum+text
        if len(value) > 20 or int(value) >= 1 << 64:
            raise ValueError("threshold must fit in a u64")
        self.minimum = value
        self.touch()
        return True

    def reshape(self, mode, detail, toggle):
        before = self.current()
        self.model.reshape(mode, detail, toggle)
        self.row = self.model.order.index(before) if before in self.model.order else 0
        self.touch()

    def scroll(self, amount):
        if self.model:
            self.row = max(0, min(len(self.model.order)-1, self.row+amount))
            self.touch()

    def activate(self):
        m, index = self.model, self.current()
        if index is None:
            return
        if not m.enter(index):
            self.launch(("file", (m.path(index), m.source.batch.value(index, "inode"))))
            return
        self.touch(first=True)

    def key(self, key, ctrl, shift):
        m = self.model
        if not m:
            return False
        if self.prefix is not None:
            if key == "return":
                self.launch(("rename", self.prefix))
                self.prefix = None
            elif key == "escape":
                self.prefix = None
            elif key == "backspace":
                self.prefix = self.prefix[:-1]
            self.touch()
            return True
        if self.minimum is not None:
            if key == "return":
                m.filter(m.column, int(self.minimum or "0"), m.reverse)
                self.minimum = None
                self.touch(first=True)
            elif key == "escape":
                self.minimum = None
            elif key == "backspace":
                self.minimum = self.minimum[:-1]
            self.touch()
            return True
        if ctrl and key == "return":
            self.launch(("command", m.pipeline()))
        elif key == "f2" or (ctrl and shift and key == "r"):
            if not m.live:
                raise ValueError("Return to the live directory to rename files")
            self.prefix = ""
            self.touch()
            return True
        elif ctrl and key == "r":
            m.refresh()
        elif ctrl and key == "f":
            self.minimum = ""
        elif key == "escape":
            m.filter(m.column, 0, m.reverse)
        elif key in ("return", "right"):
            self.activate()
            return True
        elif key in ("backspace", "left"):
            m.parent()
        elif key in ("[", "]"):
            m.seek(max(0, min(len(m.history)-1, m.at+(-1 if key == "[" else 1))))
        elif key == "tab":
            self.reshape((m.lens.mode+(-1 if shift else 1)) % 3, m.lens.detail, 0)
            return True
        elif key in ("up", "down", "pageup", "pagedown", "home", "end"):
            self.scroll({"up": -1, "down": 1, "pageup": -self.rows, "pagedown": self.rows,
                         "home": -31, "end": 31}[key])
            return True
        else:
            return False
        self.touch(first=True)
        return True

    def pointer(self, phase, x, y, *, ctrl=False, shift=False, twice=False):
        m = self.model
        if not m:
            return
        if self.brush:
            r, limit = self.brush
            amount = max(0, min(r.w-1, x-r.x))*limit//(r.w-1)
            m.filter(m.column, amount, m.reverse)
            if phase == "up":
                self.brush = None
            self.touch(first=True)
            return
        if phase != "down":
            return
        if self.prefix is not None:
            return
        for r, action, value in self.targets:
            if not r.has(x, y):
                continue
            self.minimum = None
            if action == "row":
                self.row = value
                if twice:
                    self.activate()
                else:
                    self.touch()
                return
            if action == "sort":
                m.filter(value, m.minimum if m.column == value else 0,
                         m.column == value and not m.reverse)
            elif action == "mode":
                self.reshape(value, m.lens.detail, 0)
                return
            elif action == "seek":
                m.seek(value)
            elif action == "parent":
                m.refresh(value)
            elif action == "command":
                self.key("return", True, False)
                return
            elif action == "brush":
                self.brush = (r, value)
                self.pointer("move", x, y)
                return
            else:
                self.key(action, False, False)
                return
            self.touch(first=True)
            return

    def paint(self, scene, box, active, clock):
        self.targets.clear()
        x, y, w, h = box.x, box.y, box.w, box.h
        scene.rect(x, y, w, h, "0c1520")
        if not self.model:
            icon(scene, "folder", x+23, y+21, 33, GOLD)
            ui.label(scene, x+23, y+83, "Open a granted directory", MOON, 18, 1)
            ui.mono(scene, x+23, y+114, "--image DISK --cwd DIRECTORY", ui.MUTED, 12)
            return
        m = self.model
        if w < 306 or h < 158:
            ui.label(scene, x+14, y+28, "F11   Expand Cartograph", TEAL, 13)
            return
        self._header(scene, box)
        footer = 56 if h >= 250 else 32
        available = Rect(x, y+78, w, h-78-footer)
        if m.lens.detail == 1 and w >= 661:
            split = min(298, w//3)
            self._detail(scene, Rect(x+w-split, y+78, split, available.h))
            available = Rect(x, y+78, w-split-1, available.h)
        elif m.lens.detail == 2 and available.h >= 248:
            split = min(146, available.h//2)
            self._detail(scene, Rect(x, y+h-footer-split, w, split))
            available = Rect(x, y+78, w, available.h-split)
        elif m.lens.detail == 3:
            self._detail(scene, available)
            self._footer(scene, box, footer)
            return
        with scene.clip(available.x, available.y, available.w, available.h):
            if m.lens.mode == 2:
                self._lineage(scene, available)
            else:
                self._directory(scene, available)
        self._footer(scene, box, footer)

    def _header(self, s, b):
        x, y, w = b.x, b.y, b.w
        m = self.model
        s.rect(x, y, w, 78, "122030")
        icon(s, "back", x+15, y+12, 17, TEAL if m.source.address else ui.FAINT)
        self.targets.append((Rect(x+5, y+3, 36, 34), "backspace", None))
        span = 91 if w >= 695 else 32
        start = x+w-12-3*span
        location = "cwd"+("/"+title(m.source.address) if m.source.address else "")
        ui.mono(s, x+49, y+26, fit(location, (start-x-59)//9), MOON, 14)
        for i, name in enumerate(LAYOUTS[:3]):
            r = Rect(start+i*span, y+7, span-3, 28)
            active = i == m.lens.mode
            if active:
                s.rect(r.x, r.y, r.w, r.h, "1d404d", 7)
            ink = TEAL if active else ui.MUTED
            icon(s, ("columns", "grid", "branch")[i], r.x+7, y+14, 15, ink, 1.3)
            if span > 32:
                ui.label(s, r.x+27, y+25, name, ink, 12, 1)
            self.targets.append((r, "mode", i))
        if self.prefix is not None:
            s.rect(x+11, y+42, w-22, 29, "223447", 6)
            tail = 161 if w >= 544 else 0
            limit = (w-46-tail)//8
            text = "Prefix   "+self.prefix+"|"
            ui.mono(s, x+20, y+61, text[-limit:], GOLD, 13)
            if tail:
                ui.label(s, x+w-tail-5, y+61, "Enter    Stage file moves", TEAL, 12, 1)
            return
        threshold = str(m.minimum) if self.minimum is None else self.minimum+"|"
        width = min(max(112, 70+len(threshold)*8), w-132)
        ui.mono(s, x+16, y+62, m.field+" ≥ "+threshold, TEAL if self.minimum is not None else ui.TEXT, 12)
        limit = max((m.source.batch.value(i, m.field) for i in range(m.source.batch.count)), default=0)
        tail = 171 if w >= 620 else 55
        slider = Rect(x+width+10, y+43, w-tail-width-12, 27)
        if slider.w >= 50 and limit:
            mid = slider.y+14
            dx = round((slider.w-1)*min(1, m.minimum/limit))
            s.rect(slider.x, mid-1, slider.w, 3, ui.RULE, 1.5)
            if dx:
                s.rect(slider.x, mid-1, dx, 3, TEAL, 1.5)
            circle(s, slider.x+dx, mid, 5, TEAL)
            self.targets.append((slider, "brush", limit))
        x0 = x+w-tail+10
        icon(s, "terminal", x0, y+48, 17, TEAL)
        if w >= 620:
            ui.label(s, x0+25, y+61, "Prepare in GlassTerm", TEAL, 12, 1)
        self.targets.append((Rect(x0-3, y+43, tail-13, 26), "command", None))

    def _detail(self, s, b):
        m, index = self.model, self.current()
        x, y, w, h = b.x, b.y, b.w, b.h
        s.rect(x, y, w, h, "142334")
        if index is None:
            return
        with s.clip(x, y, w, h):
            row = m.batch.row(index)
            ui.label(s, x+17, y+26, fit(title(m.path(index)), (w-38)//9), MOON, 14, 1)
            fields = [f"{n}    {row[n]}" for n in m.lens.columns if n != "path"]
            fields.append(f"Shared with    {m.source.peers[index].bit_count()}")
            for j, text in enumerate(fields):
                ui.mono(s, x+17, y+56+21*j, text, ui.MUTED, 12)

    def _visible(self, height):
        m = self.model
        self.rows = max(1, height//ROW)
        self.top = min(max(0, len(m.order)-self.rows), self.row,
                       max(self.top, self.row-self.rows+1))
        return m.order[self.top:self.top+self.rows]

    def _directory(self, s, b):
        m = self.model
        x, y, w, h = b.x, b.y, b.w, b.h
        columns = m.lens.mode == 0
        if columns and w >= 570:
            parent_w = min(234, w//4)
            s.rect(x, y, parent_w, h, "101b29")
            ui.label(s, x+15, y+22, "Locations", ui.MUTED, 12, 1)
            places = (b"", *m.source.parents)
            for i, path in enumerate(places[:max(0, (h-30)//ROW)]):
                r = Rect(x+6, y+33+i*ROW, parent_w-12, ROW-2)
                if m.source.address == path:
                    s.rect(r.x, r.y, r.w, r.h, "1c3342", 6)
                icon(s, "folder", r.x+8, r.y+6, 16, GOLD)
                name = title(path.rpartition(b"/")[2]) or "cwd"
                ui.label(s, r.x+32, r.y+19, fit(name, (parent_w-56)//8), ui.TEXT, 13)
                self.targets.append((r, "parent", path))
            x += parent_w
            w -= parent_w
        names = ["size"] if columns else [n for n in ("size", "inode", "mode", "depth")
                                          if n in m.lens.columns]
        names = names[:max(1, (w-164)//100)]
        step = min(134, max(86, w//5))
        file_w = w-len(names)*step
        s.rect(x, y, w, 31, "172536")
        ui.label(s, x+17, y+21, "Name", ui.MUTED, 12, 1)
        for j, name in enumerate(names):
            px = x+file_w+j*step
            selected = name == m.field
            ui.label(s, px+10, y+21, name.title(), TEAL if selected else ui.MUTED, 12, 1)
            if selected:
                dy = 2 if m.reverse else -2
                segment(s, ((px+52, y+16-dy), (px+56, y+16+dy), (px+60, y+16-dy)), TEAL, 1.5)
            self.targets.append((Rect(px, y, step, 32), "sort", DIR_ROWS.names.index(name)))
        shown = self._visible(h-34)
        if not shown:
            ui.label(s, x+17, y+60, "No matching entries" if m.minimum else "Empty directory", ui.MUTED)
        for j, index in enumerate(shown):
            r = Rect(x, y+33+j*ROW, w, ROW)
            focus = self.row == self.top+j
            if focus or j % 2:
                s.rect(r.x, r.y, r.w, r.h, "193c4a" if focus else "101c2a")
            if focus:
                s.rect(x, r.y, 3, ROW, TEAL)
            folder = m.source.batch.value(index, "mode") & DIR
            icon(s, "folder" if folder else "file", x+16, r.y+7, 16, GOLD if folder else ui.MUTED)
            name = title(m.path(index).rpartition(b"/")[2])
            with s.clip(x+38, r.y, file_w-41, ROW):
                ui.label(s, x+42, r.y+20, fit(name, max(4, (file_w-49)//8)), MOON, 13, int(focus))
            for i, n in enumerate(names):
                raw = str(m.batch.value(index, n))
                ui.mono(s, x+file_w+i*step+10, r.y+19, fit(raw, (step-15)//8), ui.TEXT, 12)
            self.targets.append((r, "row", self.top+j))

    def _lineage(self, s, b):
        m = self.model
        x, y, w, h = b.x, b.y, b.w, b.h
        ui.label(s, x+17, y+22, "Shared Oxbow pages", ui.MUTED, 12, 1)
        index = self.current()
        if index is None:
            ui.label(s, x+17, y+59, "No matching entries", ui.MUTED)
            return
        shown = self._visible(h-34)
        selected = m.source.peers[index]
        mid = y+48+(self.row-self.top)*ROW
        trunk = x+min(118, w//4)
        for j, other in enumerate(shown):
            py = y+48+j*ROW
            if 1 << other & selected:
                segment(s, ((x+26, mid), (x+26, py), (trunk, py)), GOLD, 2)
        segment(s, ((x+26, mid), (trunk, mid)), TEAL, 2)
        circle(s, x+26, mid, 6, TEAL)
        for j, other in enumerate(shown):
            py = y+48+j*ROW
            color = TEAL if other == index else GOLD if selected >> other & 1 else ui.FAINT
            circle(s, trunk, py, 5, color)
            name = title(m.path(other).rpartition(b"/")[2])
            with s.clip(trunk+12, py-14, x+w-trunk-82, ROW):
                ui.label(s, trunk+16, py+5, name, MOON if other == index else ui.TEXT, 13, 1)
            ui.mono(s, x+w-58, py+5, str(m.source.peers[other].bit_count()), color, 13)
            self.targets.append((Rect(x, py-14, w, ROW), "row", self.top+j))

    def _footer(self, s, b, h):
        m = self.model
        y = b.y+b.h-h
        x, w = b.x, b.w
        s.rect(x, y, w, h, "132130")
        ui.label(s, x+14, y+20, f"{len(m.order)} entries", ui.MUTED, 12)
        state = "Live" if m.live else "Read only"
        ui.mono(s, x+101, y+20, f"{state}   {m.source.generation}", TEAL if m.live else GOLD, 12)
        if w >= 508:
            start = x+265
            span = min(w-305, 380)
            s.rect(start, y+14, span, 2, "324858", 1)
            n = len(m.history)
            for i in range(n):
                at = start+span-round((n-1-i)*span/max(1, n-1))
                circle(s, at, y+15, 5 if i == m.at else 3, TEAL if i == m.at else ui.MUTED)
                self.targets.append((Rect(at-10, y+3, 20, 24), "seek", i))
        if h > 32:
            text = "Ctrl+F  Filter    F2  Rename    Tab  View    [ ]  History    Enter  Open    Super+M  Reshape"
            if self.prefix is not None:
                text = "Enter  Stage filtered files    Esc  Cancel    Folders stay in place"
            ui.mono(s, x+14, y+43, fit(text, (w-28)//7), ui.MUTED, 11)

"""Compositor-owned Constellation overview and Omni-Palette."""
from dataclasses import dataclass

import glass_chrome as ui
from glass_art import MOON, TEAL, icon
from glass_manager import Rect, SPACES
from glass_terminal import printable


@dataclass(frozen=True)
class Choice:
    action: str
    value: object
    label: str
    note: str
    symbol: str
    color: str


def overview(width, height):
    gap = 12 if width >= 1000 else 7
    w, h = (width-6*gap)//3, (height-82-4*gap)//3
    x, y = (width-3*w-2*gap)//2, 60
    return [Rect(x+i%3*(w+gap), y+i//3*(h+gap), w, h) for i in range(SPACES)]


class Shell:
    def __init__(self):
        self.panel = None
        self.query = ""
        self.index = 0
        self.targets = []

    def open(self, panel, desk):
        self.panel = None if panel == self.panel else panel
        self.query = ""
        self.index = desk.space if self.panel == "overview" else 0
        self.targets.clear()

    def close(self):
        self.panel = None
        self.query = ""
        self.targets.clear()

    def choices(self, desk, apps):
        text = self.query.strip()
        lens = getattr(apps.get(desk.front), "lens", None)
        if self.panel == "reshape":
            if not lens:
                return []
            return [Choice("setting", (desk.front, lens, setting), setting.label,
                           "Selected" if setting.active else "", "check" if setting.active else "layers",
                           TEAL if setting.active else ui.MUTED) for setting in lens.settings()]
        if text.startswith(">"):
            line = text[1:].strip()
            return [Choice("command", line, line, "Prepare in GlassTerm", "terminal", TEAL)] if line else []
        if text.startswith(("https://", "http://", "lumen:", "oxbow:")):
            return [Choice("address", text, text, "Open in Lumen", "lumen", ui.VIOLET)]
        options = []
        for owner, app in apps.items():
            item = desk.windows.get(owner)
            action = f"Workspace {item.space+1}" if item else "Open"
            options.append(Choice("application", owner, app.label, action, app.icon, app.accent))
        options.extend([
            Choice("overview", None, "Show constellations", "Super + Tab", "layers", TEAL),
            Choice("tile", None, "Tile this workspace", "Super + T", "layers", TEAL),
            Choice("command", "prism sysinfo", "System information", "Prepare in GlassTerm", "terminal", TEAL),
        ])
        if lens:
            options.append(Choice("reshape", None, "Reshape view", "Super + M", "layers", TEAL))
        words = text.casefold().split()
        return [c for c in options if all(part in (c.label+" "+c.note+
                (" conduit vesh" if c.symbol == "terminal" else "")).casefold() for part in words)]

    def text(self, text):
        if self.panel == "palette" and text == printable(text) and len(self.query+text) <= 512:
            self.query += text
            self.index = 0
            self.targets.clear()

    def key(self, key, desk, apps):
        if key == "escape":
            self.close()
            return
        if self.panel == "overview":
            if key in ("left", "h", "right", "l", "down", "j", "up", "k", "tab"):
                delta = {"left": -1, "h": -1, "down": 3, "j": 3, "up": -3, "k": -3}.get(key, 1)
                self.index = (self.index+delta) % SPACES
            elif key in tuple("123456789"):
                self.index = int(key)-1
                return "space", self.index
            elif key == "return":
                return "space", self.index
        elif self.panel in ("palette", "reshape"):
            choices = self.choices(desk, apps)
            if key == "backspace":
                self.query = self.query[:-1]
                self.index = 0
                self.targets.clear()
            elif choices and key in ("up", "down", "tab"):
                self.index = (self.index+(-1 if key == "up" else 1)) % len(choices)
            elif key == "return" and self.index < len(choices):
                c = choices[self.index]
                return c.action, c.value

    def click(self, x, y):
        for bounds, item in reversed(self.targets):
            if bounds.has(x, y):
                return item
        self.close()

    def paint(self, s, desk, apps):
        self.targets.clear()
        s.rect(0, 0, s.width, s.height, "040a14dc")
        if self.panel == "overview":
            self._overview(s, desk, apps)
        elif self.panel in ("palette", "reshape"):
            self._palette(s, desk, apps)

    def _overview(self, s, desk, apps):
        cells = overview(s.width, s.height)
        ui.label(s, cells[0].x, 38, "Constellations", MOON, 21, 1)
        ui.mono(s, cells[-1].x+cells[-1].w-212, 36, "1–9  Switch     Esc  Return", ui.MUTED, 12)
        for i, b in enumerate(cells):
            active = i == self.index
            keys = desk.panes(i)
            ui.inset(s, b, "152838" if active else "0e1c2c", TEAL if active else ui.RULE, 13)
            ui.mono(s, b.x+14, b.y+22, f"0{i+1}", TEAL if active else ui.MUTED, 13)
            ui.label(s, b.x+46, b.y+22, "Current" if i == desk.space else
                     "Empty" if not keys else f"{len(keys)} active", ui.TEXT if keys else ui.FAINT, 12)
            self.targets.append((b, ("space", i)))
            if not keys:
                continue
            # Only compositor labels and geometry appear in this view.
            # Private text, including uncommitted input, never enters it.
            left, y = b.x+12, b.y+32
            inner, height = b.w-24, b.h-42
            for j, k in enumerate(keys):
                app = apps[k]
                a = desk.bounds(k)
                x0 = left+a.x*inner//desk.width
                y0 = y+(a.y-desk.arena.y)*height//desk.arena.h
                r = Rect(x0, y0, max(1, a.w*inner//desk.width-2),
                         max(1, a.h*height//desk.arena.h-2))
                if r.w < 28 or r.h < 22 or a == desk.arena:
                    dx = min(42, inner//len(keys))
                    r = Rect(left+j*dx, y, dx-2, min(42, height))
                ui.inset(s, r, "122131", ui.origin(app), 6)
                with s.clip(r.x, r.y, r.w, r.h):
                    icon(s, app.icon, r.x+7, r.y+6, 16, app.accent, 1.5)
                    if r.w > 82:
                        ui.label(s, r.x+29, r.y+19, app.label, MOON, 11, 1)
                self.targets.append((r, ("application", k)))

    def _palette(self, s, desk, apps):
        choices = self.choices(desk, apps)
        rows = min(8, (s.height-170)//43)
        first = max(0, self.index-rows+1)
        shown = choices[first:first+rows]
        width = min(660, s.width-50)
        height = 106+max(1, len(shown))*43
        b = Rect((s.width-width)//2, min(s.height//5, (s.height-height)//2), width, height)
        ui.shadow(s, b, 16)
        ui.inset(s, b, ui.BODY, "486072", 16)
        icon(s, "search", b.x+20, b.y+19, 21, TEAL)
        line = self.query or "Find an app, open an address, or type > for Vesh"
        if self.panel == "reshape":
            line = "Reshape view    /    "+getattr(apps.get(desk.front), "label", "")
        with s.clip(b.x+55, b.y+7, b.w-124, 40):
            ui.label(s, b.x+55, b.y+35, line[-51:], MOON if self.query else ui.MUTED, 15)
        ui.mono(s, b.x+b.w-48, b.y+35, "Esc", ui.MUTED, 12)
        s.rect(b.x+1, b.y+56, b.w-2, 1, ui.RULE)
        if not shown:
            ui.label(s, b.x+25, b.y+92, "No matching actions", ui.MUTED)
        for i, c in enumerate(shown):
            row = Rect(b.x+10, b.y+64+i*43, b.w-20, 41)
            if first+i == self.index:
                s.rect(row.x, row.y, row.w, row.h, "1a3c4a", 9)
            icon(s, c.symbol, row.x+12, row.y+11, 19, c.color, 1.7)
            with s.clip(row.x+45, row.y, row.w-231, row.h):
                ui.label(s, row.x+45, row.y+26, c.label, MOON, 14, 1)
            ui.label(s, row.x+row.w-166, row.y+25, c.note, ui.MUTED, 12)
            self.targets.append((row, (c.action, c.value)))
        ui.mono(s, b.x+25, b.y+b.h-15, "↑ ↓  Choose      Enter  Select", ui.MUTED, 12)
        if choices:
            ui.mono(s, b.x+b.w-82, b.y+b.h-15, f"{self.index+1} / {len(choices)}", TEAL, 12)

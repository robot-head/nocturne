"""Keyboard, selection and Vello surface for the Conduit client."""
from glass_art import TEAL, MOON, emblem, icon
from glass_chrome import FAINT, MUTED, RED, TEXT, VIOLET, cell, label, mono
from glass_grid import Grid
from glass_terminal import Console, Line
from rv64 import ROOT
from vesh_plan import Bindings, Compiler
from wallet import RO

CARD = tuple(row[:39] for row in (ROOT/"brand/sysinfo.txt").read_text().splitlines())
GLYPH = tuple(row[:17].rstrip() for row in (ROOT/"brand/login.txt").read_text().splitlines())
COLUMNS = 99


def reflow(lines, columns):
    """Collapse only a complete sysinfo card. Keep the source line indices."""
    result, compact = list(lines), set()
    login = lines[1:6]
    if (len(login) == len(GLYPH) and lines[0].text == ""
            and all(row.style == "output" and row.text.startswith(prefix)
                    for row, prefix in zip(login, GLYPH))
            and all(login[i].text == GLYPH[i] for i in (0, 3, 4))
            and max(len(login[i].text) for i in (1, 2)) > columns):
        system, mark, proof = login[1].text[19:].partition(" [")
        host, dot, wallet = login[2].text[19:].partition("  •  ")
        if mark and dot and system.startswith("Nocturne ") and host.startswith("vesh @ "):
            facts = (system, "["+proof, host, wallet, "")
            glyph = max(map(len, facts))+19 <= columns
            for i, fact in enumerate(facts):
                text = GLYPH[i].ljust(19)+fact if glyph else fact
                result[i+1] = Line(text.rstrip(), "output")
            compact.add(-1 if glyph else -2)
    n = len(CARD)
    for i, prompt in enumerate(lines):
        if prompt.style != "prompt" or prompt.text.strip() not in ("prism sysinfo", "sysinfo"):
            continue
        rows = lines[i+1:i+1+n]
        if (len(rows) != n or all(len(row.text) <= columns for row in rows)
                or any(row.style != "output" or not row.text.startswith(prefix)
                       for row, prefix in zip(rows, CARD))):
            continue
        compact.add(i)
        for j, row in enumerate(rows):
            style = ("account", "underline")[j] if j < 2 else "fact"
            result[i+j+1] = Line(("     " if j < 2 else "")+row.text[39:], style)
    return result, compact


class ConsoleApp:
    label, domain, icon, accent = "GlassTerm", "@nocturne/conduit", "terminal", TEAL
    note = "vesh"

    def __init__(self, console: Console, preferences=None, *, open_source=None):
        self.open_source = open_source
        self.console = console
        self.preferences = preferences
        self.drag = self.chosen = None
        self.page = ()
        self.displayed = -1
        self.stamp = self.state = None
        self.counter = 0
        self.grid = None
        self.sources = {}
        self.waiting = False
        self.folders = []
        self.compact = set()

    def _sync_table(self):
        current = self.console.table
        if current is not (self.grid.table if self.grid else None):
            self.grid = Grid(current, self.console.worker, self.preferences) if current else None
            self.chosen = self.drag = self.state = None
            self.page = ()

    @property
    def lens(self):
        return self.grid.lens if self.grid and self.grid.visible else None

    def reshape(self, mode, detail, toggle):
        if self.lens is None:
            raise ValueError("no active table")
        self.grid.reshape(mode, detail, toggle)

    def _transcript(self):
        if self.grid and self.grid.visible:
            self.grid.show(False)
        self.drag = self.chosen = None

    def start(self):
        self.console.insert("prism sysinfo")
        self.console.submit()
        if self.console.poll(wait=True) != 0:
            raise RuntimeError("could not inspect the desktop session")

    def version(self):
        t = self.console
        self._sync_table()
        value = (t.tape.revision, t.serial, self.chosen, self.grid.version if self.grid else 0,
                 bool(t.control.waiting))
        if value != self.stamp:
            self.counter += 1
            self.stamp = value
        return self.counter

    def poll(self):
        result = self.console.poll()
        if result is not None:
            self.chosen = self.drag = None
        self._sync_table()
        changed = self.grid is not None and self.grid.poll()
        waiting = bool(self.console.control.waiting)
        changed |= self.waiting != waiting
        self.waiting = waiting
        return changed or result is not None or self.console.tape.revision != self.displayed

    def badge(self):
        rt = self.console.runtime
        if rt.bindings and not self.console.busy:
            chips = [n+":r" for n in self.folders if n in rt.bindings.caps
                     and rt.bindings.caps[n].rights == RO]
            if chips:
                return "["+" | ".join(chips)+"] "+rt.wallet.badge()
        return rt.wallet.badge()

    def accept_directory(self, child):
        t = self.console
        rt = t.runtime
        if t.busy or rt.exit or t.line:
            raise ValueError("GlassTerm needs an empty prompt for a directory")
        if rt.wallet.rights & RO != RO or rt.mount is not child._cwd.image:
            raise PermissionError("Directory outside the current Vesh session")
        env = rt.bindings.copy() if rt.bindings else Bindings(caps={"cwd": rt.wallet})
        label = next((f"drop{i}" for i in range(1, 9)
                      if f"drop{i}" not in env.caps and f"drop{i}" not in env.values), None)
        if not label:
            raise ValueError("All eight directory slots are in use")
        env.caps[label] = child.project(RO, RO, RO)
        command = "lsd [@cwd="+label+"]"
        Compiler(rt.wallet, env).compile(command)
        if not self.insert(command):
            return False
        rt.bindings = env
        self.folders.append(label)
        return f"Granted {label} read only. Esc to leave X-Ray, Enter to list."

    def has_selection(self):
        if self.grid and self.grid.visible:
            return bool(self.grid.selection())
        if self.chosen is None:
            return False
        tick, a, b = self.chosen
        return self.console.tape.revision == tick and a != b

    def offers_plot(self):
        self._sync_table()
        grid = self.grid
        return bool(grid and grid.visible and grid.plotting and not grid.table.closed
                    and not grid.table.pending and grid.table.chart)

    def offer_label(self):
        if self.offers_plot():
            return "Drag live plot to Folio or Lumen"
        return "Selection ready" if self.has_selection() else "No selection"

    def selection(self, at):
        if self.version() != at or not self.has_selection():
            return ""
        if self.grid and self.grid.visible:
            return self.grid.selection()
        tick, lines = self.console.tape.snapshot()
        revision, a, b = self.chosen
        if revision != tick:
            return ""
        if self.compact:
            lines, _ = reflow(lines, self.wrap[0])
        (i, left), (j, right) = sorted((a, b))
        return "\n".join(lines[k].text[left if k == i else 0:right if k == j else None]
                         for k in range(i, j+1))

    def paste(self, document):
        # The clipboard never commits a command or supplies a line break.
        return self.insert(document.text)

    def insert(self, text):
        if not self.console.insert(text):
            return False
        self._transcript()
        return True

    def scroll(self, amount):
        if self.grid and self.grid.visible:
            self.grid.scroll(amount)
            return
        self.console.scroll = max(0, min(self.console.scroll-amount, 2048))

    def key(self, key, ctrl, shift):
        term = self.console
        self._sync_table()
        if ctrl and key == "z":
            return term.suspend()
        if ctrl and key == "g" and self.grid:
            self.chosen = self.drag = self.state = None
            self.grid.show(not self.grid.visible)
            return True
        if ctrl and not shift and key == "p" and self.grid and self.grid.visible:
            return self.grid.toggle_plot()
        if (ctrl and not shift and key == "return" and self.grid and self.grid.visible
                and self.grid.plotting and self.grid.band):
            from glass_brush import filtered
            if term.line or term.busy:
                raise ValueError("An empty prompt is required for a filter")
            return self.insert(filtered(term.runtime, self.grid.table, self.grid.band))
        if key == "f8" and not ctrl and not shift and not (self.grid and self.grid.visible):
            return self._source(max(self.sources, default=-1))
        if self.grid and self.grid.visible and not ctrl:
            if self.grid.key(key):
                return True
            if key not in ("delete", "backspace", "tab"):
                return False
            self._transcript()
        if ctrl:
            if key in ("c", "l", "u", "a", "e"):
                self._transcript()
            if key == "c":
                term.interrupt()
            elif key == "l":
                term.key("clear")
            elif key == "u":
                term.key("erase")
            elif key == "a":
                term.key("home")
            elif key == "e":
                term.key("end")
            else:
                return False
            return True
        if key in ("pageup", "pagedown", "up", "down"):
            self.scroll({"pageup": -10, "pagedown": 10, "up": -1, "down": 1}[key])
            return True
        self.chosen = None
        return term.key(key)

    def _source(self, index):
        # These coordinates belong to one paint revision. A truncated
        # scrollback or another command must never redirect the action.
        if index not in self.sources or self.console.busy:
            return False
        tick, lines = self.console.tape.snapshot()
        if tick != self.displayed:
            return False
        source = self.sources[index]
        if not isinstance(source, tuple):
            if not self.open_source:
                return False
            self.open_source(source)
            return True
        start, end = source
        self.drag = None
        self.chosen = tick, (index-1, start), (index-1, end)
        columns, rows = self.wrap
        if self.compact:
            lines, _ = reflow(lines, columns)
        after = sum(1+max(0, len(line.text)-1)//self._width(line.style, columns)
                    for line in lines[index:])
        width = self._width("prompt", columns)
        after += (len(lines[index-1].text)-1)//width - start//width
        if not self.console.scroll <= after < self.console.scroll+rows:
            self.console.scroll = max(0, after-rows//2)
        return True

    def pointer(self, phase, x, y, *, ctrl=False, shift=False):
        if self.grid and self.grid.visible:
            self.grid.pointer(phase, x, y)
            return
        if not self.state or not self.page:
            return
        left, top, advance, step, last, prompt_x, first = self.state
        if phase == "down" and y >= last:
            self.drag = self.chosen = None
            self.console.cursor = min(len(self.console.line), first+max(0, round((x-prompt_x)/advance)))
            return
        if phase == "down":
            self.drag = self.chosen = None
        if self.console.tape.revision != self.displayed:
            self.drag = None
            return
        index = max(0, min(len(self.page)-1, (y-top)//step))
        n, offset, text, style = self.page[index]
        if (phase == "down" and style == "error" and top <= y < top+len(self.page)*step
                and left <= x < left+advance*len(text) and self._source(n)):
            return
        pos = max(0, min(len(text), round((x-left-(24 if style == "prompt" else 0))/advance)))
        point = n, offset+pos
        if phase == "down":
            self.drag = point
        if self.drag is not None:
            self.chosen = (self.displayed, self.drag, point)
        if phase == "up":
            self.drag = None

    @staticmethod
    def _width(style, columns):
        return max(1, columns-4 if style == "prompt" else columns)

    def _rows(self, columns, height):
        term = self.console
        tick, lines = term.tape.snapshot()
        lines, compact = reflow(lines, columns)
        if tick != self.displayed or compact != self.compact:
            self.chosen = self.drag = None
        self.compact = compact
        self.displayed = tick
        self.wrap = columns, height
        self.sources = {i: line.source for i, line in enumerate(lines)
                        if line.source and i and lines[i-1].style == "prompt"}
        page = []
        for i in range(len(lines)-1, -1, -1):
            text, style = lines[i].text, lines[i].style
            n = self._width(style, columns)
            for first in range(max(0, len(text)-1)//n*n, -1, -n):
                page.append((i, first, text[first:first+n], style))
            if len(page) >= height+term.scroll:
                break
        term.scroll = min(term.scroll, max(0, len(page)-height))
        self.page = tuple(reversed(page[term.scroll:term.scroll+height]))

    def _paint_line(self, scene, item, x, y, size):
        i, offset, text, style = item
        advance = cell(size)
        if style == "prompt":
            icon(scene, "terminal", x, y-size+1, size+1, TEAL)
            x += 24
        if self.has_selection():
            _, a, b = self.chosen
            (start, j), (end, k) = sorted((a, b))
            if start <= i <= end:
                lo = max(0, j-offset) if i == start else 0
                hi = min(len(text), k-offset) if i == end else len(text)
                if hi > lo:
                    scene.rect(x+lo*advance, y-size, (hi-lo)*advance, size+5, "21495e", 1)
        if style == "account":
            if not offset:
                emblem(scene, x, y-size, size*2.15, "0c1520")
            mono(scene, x, y, text, MOON, size)
        elif style == "underline":
            mono(scene, x, y, text, TEAL, size)
        elif style == "fact":
            prefix = max(0, 10-offset)
            mono(scene, x, y, text[:prefix], TEAL, size)
            mono(scene, x+prefix*advance, y, text[prefix:], TEXT, size)
        elif style == "output" and text[:39] in CARD:
            mono(scene, x, y, text[:39], TEAL, size)
            right = text[39:]
            if ":" in right and right.index(":") < 10:
                mono(scene, x+39*advance, y, right[:10], "8cb7c7", size)
                mono(scene, x+49*advance, y, right[10:], TEXT, size)
            else:
                mono(scene, x+39*advance, y, right, TEAL if right.startswith("=") else MOON, size)
        elif style == "output" and text.startswith(GLYPH):
            mono(scene, x, y, text[:18], TEAL, size)
            mono(scene, x+18*advance, y, text[18:], TEXT, size)
        else:
            shade = {"prompt": MOON, "note": VIOLET, "error": RED}.get(style, TEXT)
            mono(scene, x, y, text, shade, size)
            if i in self.sources and text:
                scene.rect(x, y+3, advance*len(text), 1, "a45868")

    def paint(self, scene, box, active, clock):
        t = self.console
        size = min(14, max(12, round((box.w-37)/cell(COLUMNS), 2)))
        advance = cell(size)
        step = round(size*1.47)
        left = box.x+19
        top = box.y+9
        bottom = box.y+box.h-47
        cols, rows = int((box.w-36)//advance), (bottom-top-6)//step
        t.resize(cols, rows)
        self._sync_table()
        if self.grid and self.grid.visible:
            self.displayed = t.tape.revision
            self.grid.paint(scene, box, active)
            return
        self._rows(cols, rows)
        scene.rect(box.x, box.y, box.w, box.h, "0c1520")
        for n, item in enumerate(self.page):
            self._paint_line(scene, item, left, top+step*n+round(.78*step), size)
        if t.scroll:
            label(scene, box.x+box.w-84, bottom-8, f"↑ {t.scroll} lines", MUTED, 12)
        scene.rect(box.x, bottom, box.w, 47, "121f2d")
        scene.rect(box.x, bottom, box.w, 1, "2a3c4a")
        icon(scene, "terminal", left, bottom+14, 18, TEAL)
        mono(scene, left+27, bottom+29, "vesh", TEAL, size)
        base = left+39+4*advance
        scene.rect(base, bottom+16, 1, 16, "3c4c59")
        x = base+14
        count = int((box.x+box.w-23-x)//advance)
        start = max(0, t.cursor-count+1)
        value = t.line[start:start+count]
        if t.busy:
            value = "Running…   Ctrl+Z  Pause"
            if t.control.paused:
                state = "Paused" if t.control.waiting else "Pausing…"
                value = state+"   Ctrl+Z  Resume"
            elif t.control.interrupted:
                value = "Stopping…"
            value = value[:count]
        mono(scene, x, bottom+29, value, FAINT if t.busy else MOON, size)
        if self.grid and not t.line and box.w >= 350:
            label(scene, box.x+box.w-103, bottom+29, "Ctrl+G   Table", MUTED, 12)
        elif self.sources and not t.busy and not t.line and box.w >= 350:
            label(scene, box.x+box.w-93, bottom+29, "F8   Source", MUTED, 12)
        if active and not t.busy and clock:
            scene.rect(x+(t.cursor-start)*advance, bottom+15, 2, 18, TEAL)
        self.state = left, top, advance, step, bottom, x, start

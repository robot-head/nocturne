"""A task and span lens for the current login. The chart covers the visible rows."""
import math
from subprocess import SubprocessError
from time import monotonic

import glass_chrome as ui
from glass_art import MOON, TEAL, arc, circle, icon
from glass_grid import fit
from glass_manager import Rect
from observatory import SYS, TRACE

SKY = "7fbcfa"
PALETTE = (SKY, ui.VIOLET, TEAL, ui.GREEN, ui.WARM, "ef94ba", "b7d889")
COLORS = {"idle": ui.FAINT, "running": TEAL, "completed": ui.GREEN, "failed": ui.RED,
          "stopped": ui.WARM, "cancelled": ui.WARM, "adopted": ui.VIOLET, "ok": ui.GREEN}
ROW = 32


def duration(ns):
    for scale, unit in ((10**9, "s"), (10**6, "ms"), (1000, "µs")):
        if ns >= scale:
            return f"{ns/scale:.2f} {unit}"
    return f"{ns} ns"


def name(job):
    return "Prompt" if job == 0 else f"Job {job}"


def sector(scene, cx, cy, radius, width, start, end, color):
    gap = min(.018, (end-start)*.05)
    path = arc(cx, cy, radius+width/2, start+gap, end-gap)
    arc(cx, cy, radius-width/2, end-gap, start+gap, extend=path)
    scene.path(path.close(), color)


class Observatory:
    label, domain, icon, accent = "Observatory", "@nocturne/observatory", "scope", SKY

    def __init__(self, sampler):
        self.sampler = sampler
        self.active = self.paused = self.trace = False
        self.authority = (0, 0)
        self.tasks = self.spans = ()
        self.rev = self.row = self.top = self.next_check = 0
        self.rows = 1
        self.job = self.graph = None
        self.error = self.message = ""
        self.targets = []

    def open(self):
        self.active = True
        self.next_check = 0
        self.poll()

    def close(self):
        self.active = self.paused = self.trace = False
        self.tasks = self.spans = ()
        self.authority = (0, 0)
        self.job = None
        self.sampler.clear()
        self.touch(first=True)

    def _sync(self):
        authority = self.sampler.authority()
        if self.authority == authority:
            return False
        self.authority = authority
        self.sampler.clear()
        self.trace = not bool(authority[1] & SYS) and bool(authority[1] & TRACE)
        self.tasks = self.spans = ()
        self.error = ""
        self.job = None
        self.paused = False
        self.next_check = 0
        self.touch(first=True)
        return True

    def touch(self, first=False):
        if first:
            self.row = self.top = 0
        self.targets.clear()
        self.graph = None
        self.rev += 1

    def poll(self):
        if not self.active:
            return False
        changed = self._sync()
        if not self.authority[1] or self.paused or monotonic() < self.next_check:
            return changed
        self.next_check = monotonic()+.25
        before = self.tasks, self.spans, self.error
        try:
            self.tasks, self.spans = self.sampler.read(self.authority)
            self.error = ""
        except (OSError, ValueError, SubprocessError):
            self.tasks = self.spans = ()
            self.sampler.clear()
            self.error = "Session sample unavailable"
        if before != (self.tasks, self.spans, self.error):
            self.touch()
            return True
        return changed

    def version(self):
        self._sync()
        return self.rev

    @property
    def note(self):
        if not self.authority[1]:
            return "No session grant"
        return "Paused" if self.paused else "Session   /   250 ms"

    def badge(self):
        self._sync()
        mask = self.authority[1]
        grants = [name for grant, name in ((SYS, "sys:supervisor"), (TRACE, "trace:ring"))
                  if mask & grant]
        return "["+(" | ".join(grants) or "sys:none")+"]"

    def has_selection(self):
        return False

    def insert(self, text):
        pass

    def items(self):
        if not self.trace:
            return self.tasks
        if self.job is None:
            return self.spans
        return tuple(r for r in self.spans if r["job"] == self.job)

    def scroll(self, amount):
        self.row = max(0, min(len(self.items())-1, self.row+amount))
        self.touch()

    def select(self, trace, job=None):
        if self.authority[1] & (TRACE if trace else SYS):
            self.trace, self.job = trace, job
            self.touch(first=True)
        else:
            self.message = "Start with "+("--trace to view spans" if trace else "--sys to view tasks")

    def key(self, key, ctrl=False, shift=False):
        self._sync()
        if key in (" ", "space") and self.authority[1]:
            self.paused = not self.paused
            self.next_check = 0
            self.touch()
        elif key == "tab":
            self.select(not self.trace)
        elif key in ("escape", "backspace") and self.job is not None:
            self.select(not bool(self.authority[1] & SYS))
        elif key == "return" and self.row < len(self.items()):
            job = self.items()[self.row]["job"]
            self.select(True, None if self.trace and self.job == job else job)
        elif key in ("up", "down", "home", "end", "pageup", "pagedown"):
            self.scroll({"up": -1, "down": 1, "home": -1024, "end": 1024,
                         "pageup": -self.rows, "pagedown": self.rows}[key])

    def pointer(self, phase, x, y, **_):
        if phase != "down" or self._sync():
            return
        for r, action, value in self.targets:
            if r.has(x, y):
                if action == "row":
                    self.row = value
                    self.touch()
                elif action == "tab":
                    self.select(value)
                else:
                    self.key(value)
                return
        if self.graph:
            cx, cy, radius, count = self.graph
            if math.hypot(x-cx, y-cy) < .56*radius:
                self.key("return")
            elif math.hypot(x-cx, y-cy) <= radius+5:
                angle = (math.atan2(y-cy, x-cx)+math.pi/2) % math.tau
                self.row = self.top+min(count-1, int(angle*count/math.tau))
                self.touch()

    def chart(self, s, cx, cy, radius, rows):
        size = len(rows)
        self.graph = cx, cy, radius, size
        circle(s, cx, cy, radius+8, "273a4e", stroke=1)
        circle(s, cx, cy, radius*.53, ui.INK)
        for i, row in enumerate(rows):
            angle = i*math.tau/size-math.pi/2
            end = (i+1)*math.tau/size-math.pi/2
            selected = i+self.top == self.row
            shade = PALETTE[row["job"] % len(PALETTE)]
            outcome = COLORS[row["outcome" if self.trace else "state"]]
            sector(s, cx, cy, radius*.68, radius*.2, angle, end, shade+("ff" if selected else "98"))
            sector(s, cx, cy, radius*.9, radius*.15, angle, end, outcome+("ff" if selected else "ad"))
            if selected:
                sector(s, cx, cy, radius+8, 2.5, angle, end, MOON)
                mid = (angle+end)*.5
                circle(s, cx+math.cos(mid)*(radius+8), cy+math.sin(mid)*(radius+8), 4, MOON)
        item = rows[self.row-self.top]
        title = name(item["job"])
        detail = duration(item["duration_ns"]) if self.trace else item["state"]
        for line, dy, fs, paint in ((title, 0, 16, MOON), (detail, 20, 12, ui.MUTED)):
            text = fit(line, int(radius*.88/ui.cell(fs)))
            ui.mono(s, cx-len(text)*ui.cell(fs)/2, cy+dy, text, paint, fs)

    def paint(self, s, r, focus, clock):
        self._sync()
        self.targets.clear()
        self.graph = None
        left, y, right = r.x+16, r.y, r.x+r.w-16
        items = self.items()
        for i, title in enumerate(("Tasks", "Spans")):
            x = left+i*81
            tab = Rect(x, y+10, 77, 28)
            self.targets.append((tab, "tab", bool(i)))
            if i == self.trace:
                s.rect(x, tab.y, tab.w, tab.h, "243f57", 7)
            ui.label(s, x+16, y+29, title, SKY if i == self.trace else ui.MUTED, 13, 1)
        if self.authority[1]:
            button = Rect(right-94, y+10, 94, 28)
            self.targets.append((button, "key", " "))
            color = ui.WARM if self.paused else TEAL
            s.rect(button.x, button.y, button.w, button.h, color+"18", 7)
            circle(s, button.x+15, y+24, 3.3, color)
            ui.label(s, button.x+26, y+29, "Resume" if self.paused else "Pause", color, 13, 1)
        if r.w >= 560 and self.job is not None:
            ui.label(s, left+184, y+29, name(self.job)+"   /   Esc to return", ui.MUTED, 13)
        s.rect(r.x, y+48, r.w, 1, ui.RULE)
        if not items:
            heading = self.error or ("No spans in this view" if self.authority[1] else "Session data is private")
            detail = ("Esc to return to tasks" if self.job is not None else "Run a command in GlassTerm")
            if self.error:
                detail = "Try reopening Observatory"
            if not self.authority[1]:
                detail = "Start VesperGlass with --sys or --trace"
            line = y+max(82, r.h//2)
            icon(s, "scope", left+2, line-15, 33, SKY)
            ui.label(s, left+49, line, heading, MOON, 15, 1)
            ui.label(s, left+49, line+22, detail, ui.MUTED, 12)
            return

        room = r.h-49
        footer = 64 if room >= 198 else 0
        tall = room >= 390
        if tall:
            footer += 30
        wide = r.w >= 774 and room >= 354
        self.rows = max(1, min(64, (room-footer-39)//ROW))
        self.row = max(0, min(len(items)-1, self.row))
        self.top = max(0, min(max(0, len(items)-self.rows), self.row, max(self.top, self.row-self.rows+1)))
        page = items[self.top:self.top+self.rows]
        selected = items[self.row]
        end = r.y+r.h-footer
        if wide:
            chart = min(406, r.w//3)
            s.rect(left+chart-1, y+60, 1, end-y-74, ui.RULE)
            ui.label(s, left+9, y+74, "VISIBLE  /  "+str(len(page)), ui.MUTED, 11, 1, .4)
            self.chart(s, left+chart//2-6, (y+end+55)//2, min(chart//2-33, (end-y-148)//2), page)
            for i, label in enumerate(("Job", "Status")):
                x = left+chart//2-78+i*78
                circle(s, x, end-26, 4, SKY if not i else ui.GREEN)
                ui.label(s, x+13, end-21, label, ui.MUTED, 13)
            left += chart+16
        span = right-left
        state = "outcome" if self.trace else "state"
        field = "duration_ns" if self.trace else "fuel"
        long = span >= 492
        label_x = left+12
        state_x = left+(min(214, span//3) if long else span//3)
        val_x = right-(114 if long else 90)
        ui.label(s, label_x, y+74, "STAGE" if self.trace else "TASK", ui.MUTED, 11, 1, .4)
        ui.label(s, state_x, y+74, "STATUS", ui.MUTED, 11, 1, .4)
        ui.label(s, val_x, y+74, "DURATION" if self.trace else "CHECKS", ui.MUTED, 11, 1, .4)
        scale = max(1, max(item[field] for item in page))
        for i, item in enumerate(page):
            rect = Rect(left, y+85+i*ROW, span, ROW-2)
            self.targets.append((rect, "row", i+self.top))
            line = rect.y+20
            if i+self.top == self.row:
                s.rect(left, rect.y, span, ROW-2, "22364a", 6)
            shade = PALETTE[item["job"] % len(PALETTE)]
            s.rect(left+3, rect.y+7, 3, 16, shade, 1.5)
            title = (item["stage"] if self.trace else name(item["job"]))
            if long and self.trace:
                title = str(item["job"])+"  "+title
            ui.mono(s, label_x, line, fit(title, (state_x-label_x-8)//8), MOON, 13)
            ui.label(s, state_x, line, item[state], COLORS[item[state]], 12.5)
            if long:
                x, width = state_x+91, val_x-state_x-107
                s.rect(x, line-8, width, 5, "30465a", 2)
                if item[field]:
                    s.rect(x, line-8, max(2, width*item[field]/scale), 5, shade, 2)
            value = duration(item[field]) if self.trace else str(item[field])
            ui.mono(s, val_x, line, fit(value, (right-val_x)//8), MOON, 13)

        if footer:
            x = r.x+21
            s.rect(r.x, end, r.w, 1, ui.RULE)
            if self.trace and r.w < 752:
                detail = (f'#{selected["sequence"]}   {name(selected["job"])}   /   '
                          f'{selected["stage"]}   /   {duration(selected["duration_ns"])}')
            elif self.trace:
                detail = (f'{name(selected["job"])}   /   #{selected["sequence"]}   {selected["stage"]}'
                          f'   /   Start {selected["start_ns"]} ns   /   {duration(selected["duration_ns"])}')
            else:
                detail = (f'Depth {selected["stack"]}   /   Escrow {selected["escrow"]} B'
                          f'   /   Cache {selected["cache"]} B   /   Trend {selected["trend"]} checks per sample')
            ui.mono(s, x, end+24, fit(detail, (r.w-40)//8), MOON, 12.5)
            hint = "Tab   View      Enter   Focus job      Space   Pause"
            if self.job is not None:
                hint = "Esc   Return      Enter   All spans      Space   Pause"
            if r.w >= 664:
                hint += "       "+str(self.row+1)+" / "+str(len(items))
            ui.label(s, x, end+47, hint, ui.MUTED, 12.5)
            if tall:
                ui.label(s, x, end+73, "Hosted session    /    Device counters unavailable", ui.FAINT, 12.5)

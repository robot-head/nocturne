"""Lense is a Folio view. All slow services operate on immutable revisions."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import subprocess

from blake3 import blake3

from atelier_front import Span
from atelier_lense import Lense, source_of
from chronicle import Cursor, Trace
from folio_metrics import BYTES
from glass_art import TEAL, MOON
from glass_chrome import FAINT, GREEN, MUTED, RED, RULE, TEXT, VIOLET, WARM, cell, label, mono
from glass_manager import Rect
from glass_terminal import printable

PAGES = ("Scope", "Goals", "Code", "Proof", "Time")
MODE = {"linear": TEAL, "pinned": WARM, "contended": VIOLET, "lifo": RED}
TOOLS = {"g": "Checker", "j": "Completion", "m": "RV64", "b": "eBPF", "p": "Lean"}
DECLINED = (ValueError, IndexError, RuntimeError, OSError, subprocess.SubprocessError)


def perform(name, module, byte, history):
    if name == "Completion":
        from atelier_completion import complete
        return complete(module, byte, history)
    source = source_of(module.rope)
    if name == "Checker":
        from atelier_checker import checker
        return checker().query(source)
    if name in ("RV64", "eBPF"):
        from atelier_machine import inspect_revision
        return inspect_revision(source, "rv64" if name == "RV64" else "bpf")
    from atelier_proof import extract, replay
    return replay(source) if name == "Logos" else extract(source)


def tiles(box):
    if box.w >= 680:
        w = min(435, max(298, int(box.w*.355)))
        return Rect(box.x, box.y, box.w-w, box.h), Rect(box.x+box.w-w, box.y, w, box.h)
    h = min(244, box.h//2)
    return Rect(box.x, box.y, box.w, box.h-h), Rect(box.x, box.y+box.h-h, box.w, h)


@dataclass(frozen=True)
class Request:
    stamp: tuple
    tool: str
    future: object


class Studio:
    def __init__(self, editor, trace=None):
        self.pool = ThreadPoolExecutor(1, thread_name_prefix="atelier")
        self.request = self.stamp = self.module = None
        self.cursor = self.inspection = self.place = None
        self.history = ()
        self.enabled = True
        self.lens = Lense()
        self.tab = self.offset = 0
        self.scrolled_end = False
        self.message = ""
        self.results = {}
        self.sync(editor)
        if trace is not None:
            data, root = trace
            if not self.module:
                raise ValueError("trace requires source")
            log = Trace.load(source_of(self.module.rope), data, root)
            self.cursor = Cursor(log).move(len(log.events))
            self.tab = 4

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)

    def page(self, index):
        self.tab, self.offset = index, 0
        self.scrolled_end = False

    def sync(self, editor):
        stamp = editor.document.identity, editor.revision
        if not self.stamp or self.stamp[:2] != stamp:
            self.results.clear()
            self.offset = 0
            self.inspection = self.module = self.cursor = None
            self.message = ""
            try:
                self.module = self.lens.publish(editor.tree)
                self.hash = blake3(source_of(self.module.rope)).hexdigest()[:10]
            except DECLINED:
                self.message = "Cannot index this revision"
        current = (*stamp, editor.choices)
        if self.stamp != current:
            self.stamp = current
            self.results.pop("Completion", None)
            self.chosen = 0
            self.byte = editor.tree.position(editor.point).byte
            self.inspection = None
            if self.module:
                try:
                    self.inspection = self.lens.at(self.byte)
                except DECLINED:
                    self.message = "Query unavailable here"

    def begin(self, name):
        if self.request or not self.module:
            return
        self.message = ""
        self.results.pop(name, None)
        self.page({"Checker": 0, "Completion": 0, "RV64": 2, "eBPF": 2,
                   "Lean": 3, "Logos": 3}[name])
        self.request = Request(self.stamp, name, self.pool.submit(
            perform, name, self.module, self.byte, self.history))

    def poll(self, editor):
        job = self.request
        if not job or not job.future.done():
            return False
        self.request = None
        self.sync(editor)
        if self.stamp[:2] != job.stamp[:2] or (job.tool == "Completion" and self.stamp != job.stamp):
            return True
        try:
            result = job.future.result()
            slot = "Code" if job.tool in ("RV64", "eBPF") else job.tool
            self.results[slot] = result
            if job.tool == "Completion":
                self.chosen = 0
                if not result.ghosts:
                    self.message = "No typechecked replacement"
        except DECLINED:
            self.message = job.tool+" declined this revision"
        return True

    def accept(self, editor, batch):
        revision = batch.accept(self.module, self.chosen)
        first = editor.tree.position(batch.location.start, BYTES).scalar
        end = editor.tree.position(batch.location.end, BYTES).scalar
        ghost = batch.ghosts[self.chosen]
        editor.select(first, end)
        editor.insert(ghost.text)
        if source_of(editor.tree) != source_of(revision.rope):
            editor.undo()
            raise ValueError("Folio declined the checked edit")
        self.history = (*self.history[-63:], ghost.event)
        self.sync(editor)

    def key(self, editor, key, ctrl, shift):
        if not self.enabled:
            return False
        self.sync(editor)
        completion = self.results.get("Completion")
        if ctrl and key == "k":
            self.page((self.tab+(-1 if shift else 1)) % len(PAGES))
        elif ctrl and key in TOOLS:
            self.begin("Logos" if key == "p" and shift else TOOLS[key])
        elif ctrl and key in ("up", "down"):
            if key == "up" or not self.scrolled_end:
                self.offset = max(0, self.offset+(1 if key == "down" else -1)*(10 if shift else 1))
        elif ctrl and key in ("right", "left") and self.tab == 4 and self.cursor:
            delta = (1 if key == "right" else -1)*(16 if shift else 1)
            target = max(0, min(len(self.cursor.trace.events), self.cursor.tick+delta))
            self.cursor.move(target)
        elif not ctrl and completion and completion.ghosts and self.tab == 0:
            if key == "tab":
                self.accept(editor, completion)
            elif key in ("down", "up"):
                self.chosen = (self.chosen+(1 if key == "down" else -1)) % len(completion.ghosts)
            elif key == "escape":
                self.results.pop("Completion")
            else:
                return False
        else:
            return False
        return True

    def scope_rows(self):
        batch = self.results.get("Completion")
        if batch and batch.ghosts:
            yield ("CHECKED EDITS  /  TAB TO ACCEPT", TEAL, None)
            for i, ghost in enumerate(batch.ghosts):
                yield (("› " if i == self.chosen else "  ")+ghost.text,
                       MOON if i == self.chosen else MUTED, None)
        check = self.results.get("Checker")
        if check:
            yield ("CHECKED" if check.clean else "SEMANTICS", GREEN if check.clean else RED, None)
            if check.refusal:
                yield (check.refusal, WARM, None)
            for d in check.findings[:24]:
                yield (d.code+"  "+d.message, RED, d.span)
                for r in d.related[:4]:
                    yield (r.message, MUTED, r.span)
        info = self.inspection
        known = set() if info is None else {h.span.start+info.interval.at for h in info.view.holes}
        for d in self.module.diagnostics[:6]:
            if d.span.start in known and d.message == "expected expression":
                continue
            yield (d.message, RED, d.span)
        if not self.inspection:
            yield ("MODULE", TEAL, None)
            for part in self.module.intervals[:512]:
                item = part.item
                yield (item.kind+"   "+item.name, TEXT, Span(part.at, part.end))
            return
        data = self.inspection
        view, at = data.view, data.interval.at
        item = data.interval.item
        yield (item.kind+"  "+item.name, MOON, Span(at, data.interval.end))
        for tile in view.tiles:
            if tile.kind == "hole" and tile.span.start+at in known:
                continue
            yield (tile.kind+"  "+tile.message, RED, tile.span.shift(at))
        for hole in view.holes:
            yield ("?"+hole.name+"   →   "+(hole.expected or "unknown"), WARM, hole.span.shift(at))
            if hole.delta:
                yield ("Consume   "+", ".join(l.binding.name for l in hole.delta), MUTED, None)
            for resource, bound in (("Fuel", hole.fuel), ("Stack", hole.stack)):
                if bound != (1 << 64)-1:
                    yield (resource+" left   "+(str(bound) if bound is not None else "?"), TEXT, None)
        if view.header and (view.header.grades or view.header.effects):
            yield ("EFFECTS  /  GRADES", VIOLET, None)
            for grade in view.header.grades:
                yield (f"{grade.resource}   {grade.comparison} {grade.expression}", TEXT, None)
            for effect in view.header.effects:
                yield (effect, TEXT, None)
        yield ("LIFELINES", TEAL, None)
        if not view.lanes:
            yield ("No bindings here", MUTED, None)
        for lane in view.lanes:
            active = lane.live(self.byte-at)
            b = lane.binding
            line = f"{b.name}   {b.type}"
            mode = " · ".join((b.passing, *lane.modes)).strip(" ·")
            where = lane.used if lane.used and not active else b.span
            yield (("● " if active else "○ ")+line, MOON if active else MUTED, where.shift(at))
            if mode:
                yield ("  "+mode, MODE.get(next(iter(lane.modes), ""), VIOLET), b.span.shift(at))
        if view.holes:
            yield ("COMPLETION", VIOLET, None)
            yield ("Ctrl J     Check candidates", TEXT, None)
            yield ("↑ ↓        Choose a preview", MUTED, None)
            yield ("Tab        Apply to buffer", MUTED, None)
            yield ("Esc        Dismiss", MUTED, None)
        else:
            yield ("SUNDANCE", VIOLET, None)
            yield from self.goal_rows()

    def goal_rows(self):
        info = self.inspection
        if not info or not info.goals:
            yield ("No local goals here", MUTED, None)
            return
        for goal in info.goals:
            verdict = goal.verdict
            mark = verdict.status
            ink = GREEN if mark == "proved" else RED if verdict.bindings else WARM
            at = goal.span.shift(info.interval.at)
            yield (goal.label, TEXT, at)
            yield (f"  {mark}  ·  {verdict.gates} gates", ink, at)
            for name, value in verdict.bindings:
                yield (f"  {name} = {value}", RED, at)

    def code_rows(self):
        output = self.results.get("Code")
        if output is None:
            yield ("MACHINE CODE", TEAL, None)
            yield ("Ctrl M     RV64", TEXT, None)
            yield ("Ctrl B     eBPF", TEXT, None)
            return
        yield (output.evidence, GREEN, None)
        yield ("BLAKE3  "+output.artifact[:16], MUTED, None)
        for row in output.lines:
            if row.source_line is not None:
                yield ("Line "+str(row.source_line), VIOLET, None)
            yield (f"{row.address:06x}   {row.encoding}", MUTED, None)
            yield (row.instruction, TEXT, None)

    def proof_rows(self):
        proof = self.results.get("Logos")
        emitted = self.results.get("Lean")
        yield ("LEAN 4  /  LOGOS", VIOLET, None)
        if proof:
            report = proof.certificate.closure
            yield (f"Verified  ·  {report.checked} checked", GREEN, None)
            yield (f"{report.controls} rejection controls", TEXT, None)
            yield ("Kernel  "+report.kernel[:16], MUTED, None)
        else:
            yield ("No proof replay for this revision", MUTED, None)
        if emitted:
            yield (("HandlerCPS" if emitted.handlers else "Model")+"  "+emitted.digest[:12], TEAL, None)
            for row in emitted.obligations:
                yield (row, TEXT, None)
        else:
            yield ("Ctrl P             Extract", TEXT, None)
        if not proof:
            yield ("Ctrl Shift P   Replay policy", TEXT, None)

    def time_rows(self):
        c = self.cursor
        if c is None:
            yield ("CHRONICLE", TEAL, None)
            yield ("Open a matching trace and root", MUTED, None)
            return
        history = c.trace.events
        last = history[max(0, c.tick-1)]
        frame = c.frame(last.capsule, 0, 48)
        yield (f"TICK  {c.tick}  /  {len(history)}", TEAL, None)
        if c.tick:
            yield (f"{last.op.name}  ·  capsule {last.capsule}", TEXT, None)
            if frame.peer is not None:
                yield ("Peer  "+str(frame.peer), VIOLET, None)
        yield ("MEMORY  /  64-BIT LE", MUTED, None)
        for offset in range(0, len(frame.memory), 8):
            value = int.from_bytes(frame.memory[offset:offset+8], "little")
            yield (f"{offset:04x}    {value:016x}", TEXT, None)
        for event in c.trace.assertions()[:12]:
            yield (f"Failed at tick {event.tick}", RED, None)

    def pointer(self, editor, phase, x, y):
        if not self.enabled or not self.place or not self.place.has(x, y):
            return False
        if phase != "down":
            return True
        self.sync(editor)
        box = self.place
        if 36 <= y-box.y < 64:
            self.page(min(4, (x-box.x)*5//box.w))
        elif self.tab == 4 and self.cursor and 70 <= y-box.y <= 90:
            n = len(self.cursor.trace.events)
            self.cursor.move(round(n*max(0, min(1, (x-box.x-14)/(box.w-28)))))
        elif self.drawn == self.stamp:
            for rect, span in self.targets:
                if rect.has(x, y):
                    editor.select(editor.tree.position(span.start, BYTES).scalar)
                    break
        return True

    def paint(self, scene, box):
        self.place = box
        self.drawn, self.targets = self.stamp, []
        x, y, w, h = box.x, box.y, box.w, box.h
        with scene.clip(x, y, w, h):
            scene.rect(x, y, w, h, "0e1825")
            scene.rect(x, y, 1, h, RULE)
            label(scene, x+15, y+24, "LENSE", TEAL, 12, 1, 1)
            if self.module and w >= 230:
                mono(scene, x+w-98, y+24, self.hash, MUTED, 12)
            for i, name in enumerate(PAGES):
                left, right = x+i*w//5, x+(i+1)*w//5
                if i == self.tab:
                    scene.rect(left+2, y+35, right-left-3, 27, "1b3243", 4)
                    scene.rect(left+5, y+61, right-left-10, 2, TEAL)
                label(scene, (left+right)/2-len(name)*3.15, y+53, name,
                      MOON if i == self.tab else MUTED, 11.5, 1)
            top = y+72
            if self.tab == 4 and self.cursor:
                n = len(self.cursor.trace.events)
                fraction = self.cursor.tick/n
                scene.rect(x+14, top+7, w-28, 3, RULE, 1)
                scene.rect(x+14, top+7, max(1, (w-28)*fraction), 3, TEAL, 1)
                scene.rect(x+10+(w-28)*fraction, top+4, 8, 9, MOON, 4)
                top += 22
            if self.request or self.message:
                hint = self.request.tool+" running…" if self.request else self.message
                mono(scene, x+14, top+14, hint, WARM, 12)
                top += 22
            if self.module:
                available = max(0, (y+h-36-top)//21)
                lines = (self.scope_rows, self.goal_rows, self.code_rows,
                         self.proof_rows, self.time_rows)[self.tab]
                limit = max(8, int((w-30)//cell(12)))
                # Keep the last page on screen even after a large scroll.
                window = deque(maxlen=available)
                self.scrolled_end = True
                total = 0
                for row in lines():
                    if total >= self.offset+available:
                        self.scrolled_end = False
                        break
                    window.append(row)
                    total += 1
                self.offset = max(0, total-available)
                for i, (line, ink, target) in enumerate(window):
                    pos = top+i*21
                    value = printable(line)
                    if len(value) > limit:
                        value = value[:limit-1]+"…"
                    mono(scene, x+14, pos+15, value, ink, 12)
                    if target:
                        self.targets.append((Rect(x, pos, w, 21), target))
            scene.rect(x+1, y+h-32, w-1, 32, "172334")
            hint = ("Ctrl J  Suggest    Ctrl G  Check", "Ctrl ↑ ↓  Scroll goals", "Ctrl M  RV64    Ctrl B  eBPF",
                    "Ctrl P  Lean    + Shift  Replay", "Ctrl ← →  Step    + Shift  Skip")[self.tab]
            mono(scene, x+14, y+h-11, hint, MUTED, 11.5)

    def markings(self, scene, editor, box, page, left, top, line, advance):
        if not self.inspection:
            return
        item = self.inspection
        base = item.interval.at
        spans = []
        for tile in item.view.tiles[:32]:
            spans.append((tile.span.shift(base), RED))
        for hole in item.view.holes[:16]:
            spans.append((hole.span.shift(base), WARM))
        for g in item.goals:
            if g.verdict.bindings:
                spans.append((g.span.shift(base), RED))
        check = self.results.get("Checker")
        if check:
            spans.extend((d.span, RED) for d in check.findings[:16])
        tree = editor.tree
        lanes = [l for l in item.view.lanes if l.modes][:4]
        limits = [(t.binding.span.start+base, (t.used.end if t.used else t.end)+base,
                   MODE.get(t.modes[0], VIOLET)) for t in lanes]
        batch = self.results.get("Completion")
        for i, row in enumerate(page):
            y = top+i*line
            a, b = tree.position(row.start).byte, tree.position(row.end).byte
            if batch and batch.ghosts and self.tab == 0 and a <= batch.location.start < b:
                text = "  →  "+batch.ghosts[self.chosen].text
                right = left+len(row.text)*advance
                if right+len(text)*cell(12) < box.x+box.w-8:
                    mono(scene, right, y+16, text, TEAL, 12)
            for j, (begin, end, ink) in enumerate(limits):
                if begin <= b and end > a:
                    scene.rect(box.x+6+j*4, y, 2, line, ink)
            for span, ink in spans:
                if row.text and span.start < b and span.end > a:
                    start = tree.position(max(a, span.start), BYTES).scalar
                    end = tree.position(min(b, span.end), BYTES).scalar
                    scene.rect(left+(start-row.start)*advance, y+line-2,
                               max(2, (end-start)*advance), 1.5, ink)

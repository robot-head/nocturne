"""Folio as a compositor client. Workspace files are opened only through Oxbow."""
import os
import re

from folio import Editor
from glass_art import MOON, TEAL
from glass_chrome import FAINT, GREEN, MUTED, RULE, TEXT, VIOLET, WARM, cell, inset, label, mono
from glass_constellation import DomainKind
from glass_manager import Rect
from glass_terminal import printable
from rv64 import ROOT
from wallet import RO, RW, Wallet
from workspace_doc import Document

NUMBER = r"\b(?:0[xX][0-9a-fA-F]+|0[bB][01]+|\d+)(?:[ui]\d+)?\b"
TOKEN = re.compile(r'//.*|"(?:[^"\\]|\\.)*"|'+NUMBER+r'|@?\b\w+\b|->')
KEYWORDS = set("pub copy struct fn let if else while for in inout sink return as use eff "
               "linear affine pinned contended lifo match enum lazy clock type const mut".split())


def syntax(text):
    offset = count = 0
    for token in TOKEN.finditer(text):
        word = token[0]
        if word.startswith("//"):
            color = "7d98a9"
        elif word.startswith('"'):
            color = GREEN
        elif word[0].isdigit():
            color = WARM
        elif word in KEYWORDS or word.startswith("@") or word == "->":
            color = VIOLET
        elif word[0].isupper() or re.fullmatch("[ui][0-9]+|bool", word):
            color = TEAL
        elif text[token.end():].startswith(("(", "[")):
            color = "92c9ff"
        else:
            continue
        yield offset, text[offset:token.start()], TEXT
        yield token.start(), word, color
        offset = token.end()
        count += 1
        if count == 24:
            break
    yield offset, text[offset:], TEXT


class FolioApp:
    label, domain, icon, accent = "Folio", "@nocturne/folio", "editor", VIOLET
    domain_kind = DomainKind.NATIVE_VESPER

    def __init__(self, wallet, filename=None, *, atelier=False, trace=None):
        self.wallet = wallet.project(wallet.rights & RW, RW) if wallet.rights & RO == RO else Wallet()
        self.default_name = "evening.ves"
        if filename:
            self.editor = Editor.open(self.wallet, filename)
        elif atelier or trace is not None:
            source = (ROOT/"examples/atelier/handoff.ves.txt").read_text()
            self.default_name = "handoff.ves"
            self.editor = Editor(Document(source))
            self.editor.select(source.index("?retire"))
        else:
            # A copy of a real checked Vesper module. Never bind a host path for writing.
            source = (ROOT/"examples/evening/src/lib.ves").read_text()
            self.editor = Editor(Document(source))
        self.stamp = None
        self.counter = 0
        self.dialog = self.drag = self.state = None
        self.query = self.clipboard = ""
        self.page = ()
        self.reveal = True
        self.message = ""
        self.width = 80
        self.height = 20
        self.studio = None
        self.transcluded = None

    def attach_transclusion(self, card):
        self.transcluded = card
        self.counter += 1
        self.message = f"Pinned live ViewHolderCap: {card.title}"
        if atelier or trace is not None:
            self._attach(trace)

    def _attach(self, trace=None):
        from glass_atelier import Studio
        self.studio = Studio(self.editor, trace)
        self.label = "Atelier"

    def close(self):
        if self.studio:
            self.studio.close()

    @property
    def note(self):
        name = printable(os.fsdecode(self.editor.name)) if self.editor.name else self.default_name
        return ("●  " if self.editor.dirty else "")+name[:90]

    def version(self):
        current = self.editor.document.identity, self.editor.revision, self.editor.choices
        if self.stamp != current:
            self.stamp = current
            self.counter += 1
        return self.counter

    def badge(self):
        return self.wallet.badge()

    def poll(self):
        return self.studio.poll(self.editor) if self.studio else False

    def has_selection(self):
        return any(s.start != s.end for s in self.editor.choices)

    def selection(self, at):
        return self.editor.selected() if at == self.version() else ""

    def paste(self, document):
        if self.dialog:
            return False
        return self.insert(document.text)

    def insert(self, text):
        if self.dialog:
            if len(self.query)+len(text) <= 240 and printable(text) == text:
                self.query += text
                return True
            return False
        self.reveal = True
        return self.editor.insert(text)

    def scroll(self, amount):
        self.reveal = False
        self.editor.scroll(amount, self.width)

    def prompt(self, action):
        if action == "open" and self.editor.dirty:
            raise ValueError("Save changes or undo them before opening another file")
        if action in ("open", "save") and not self.wallet.rights:
            raise PermissionError("Open with --image and --cwd to use Oxbow files")
        self.dialog = action
        self.query = ""

    def _answer(self):
        action, query = self.dialog, self.query
        if not query:
            self.dialog = None
            return
        if action == "open":
            self.editor = Editor.open(self.wallet, query)
            self.clipboard = ""
        elif action == "save":
            self.editor.save(wallet=self.wallet, name=query)
            self.message = "Saved to Oxbow"
        elif action == "find":
            e = self.editor
            point = e.choices[-1].end
            at = find(e.tree, query, point)
            if at is None:
                self.message = "No matches"
            else:
                e.select(at, at+len(query))
        self.dialog = None
        self.reveal = True
        self.drag = None

    def key(self, key, ctrl, shift):
        e = self.editor
        if self.dialog:
            if key == "escape":
                self.dialog = None
            elif key == "backspace":
                self.query = self.query[:-1]
            elif key == "return":
                self._answer()
            return True
        self.reveal = True
        if ctrl and key == "l":
            if self.studio is None:
                self._attach()
            else:
                self.studio.enabled = not self.studio.enabled
                self.label = "Atelier" if self.studio.enabled else "Folio"
            return True
        if self.studio and self.studio.key(e, key, ctrl, shift):
            return True
        if ctrl:
            if key in ("home", "end"):
                e.move("first" if key == "home" else "last", self.width, extend=shift)
            elif key == "a":
                e.select(0, len(e.tree))
            elif key in ("z", "y"):
                e.undo(redo=shift or key == "y")
            elif key == "o":
                self.prompt("open")
            elif key == "s":
                if shift or e.name is None:
                    self.prompt("save")
                else:
                    e.save()
                    self.message = "Saved to Oxbow"
            elif key == "f":
                self.prompt("find")
            elif key in ("c", "x") and self.has_selection():
                self.clipboard = e.selected()
                if key == "x":
                    e.insert("")
            elif key == "v" and self.clipboard:
                e.insert(self.clipboard)
            else:
                return False
        elif key in ("left", "right", "up", "down", "home", "end", "pageup", "pagedown"):
            e.move(key, self.width, extend=shift, page=max(1, self.height-1))
        elif key in ("delete", "backspace"):
            e.erase(backward=key == "backspace")
        elif key == "return":
            e.insert("\n")
        elif key == "tab":
            e.insert("    ")
        elif key == "escape":
            e.select(e.point)
        else:
            return False
        return True

    def pointer(self, phase, x, y, *, ctrl=False, shift=False):
        if not self.state or self.dialog:
            return
        if self.studio and self.studio.pointer(self.editor, phase, x, y):
            self.drag = None
            self.reveal = True
            return
        left, top, advance, step, revision = self.state
        if revision != self.editor.revision:
            self.drag = None
            return
        i = max(0, min(len(self.page)-1, (y-top)//step))
        pos = self.page[i].point(round((x-left)/advance))
        if phase == "down":
            self.drag = None if ctrl else self.editor.choices[-1].anchor if shift else pos
            self.editor.select(self.drag if self.drag is not None else pos, pos, add=ctrl)
        elif self.drag is not None:
            self.editor.select(self.drag, pos)
        if phase == "up":
            self.drag = None

    def paint(self, scene, box, active, clock):
        e = self.editor
        lens = self.studio if self.studio and self.studio.enabled else None
        if lens:
            from glass_atelier import tiles
            lens.sync(e)
            box, panel = tiles(box)
        size = 14 if box.w >= 560 else 13
        advance, step = cell(size), size+8
        gutter = max(48, len(str(e.tree.summary.lines+1))*9+22) + (17 if lens else 0)
        left, top = box.x+gutter+14, box.y+12
        bottom = box.y+box.h-32
        self.width = int((box.w-gutter-32)//advance)
        self.height = (bottom-top-8)//step
        self.page = e.rows(self.width, self.height, reveal=self.reveal)
        self.state = left, top, advance, step, e.revision
        self.reveal = False
        scene.rect(box.x, box.y, box.w, box.h, "101926")
        scene.rect(box.x+gutter, box.y, 1, box.h, "1d2a38")
        for i, row in enumerate(self.page):
            y = top+i*step
            focused = row.contains(e.point)
            if focused:
                scene.rect(box.x, y, box.w, step, "1a293b")
            if not row.continued:
                num = str(row.number+1)
                mono(scene, left-28-len(num)*cell(12), y+16, num, VIOLET if focused else FAINT, 12)
            elif row.text:
                mono(scene, left-34, y+16, "↳", FAINT, 12)
            for s in e.choices:
                a, b = max(s.start, row.start), min(s.end, row.end)
                if a < b:
                    scene.rect(left+(a-row.start)*advance, y, (b-a)*advance, step, "37486a", 1)
                if active and clock and row.contains(s.head):
                    scene.rect(left+(s.head-row.start)*advance, y+2, 1.6, step-4, MOON)
            for col, text, color in syntax(printable(row.text.replace("\t", "→"))):
                mono(scene, left+col*advance, y+16, text, color, size)
        if lens:
            lens.markings(scene, e, box, self.page, left, top, step, advance)
            lens.paint(scene, panel)
        if self.transcluded and box.w >= 340 and box.h >= 200:
            card = self.transcluded
            cw, ch = min(250, box.w - 36), 86
            cx, cy = box.x + box.w - cw - 14, bottom - ch - 10
            inset(scene, Rect(cx, cy, cw, ch), "101f2d", TEAL, 8)
            label(scene, cx + 10, cy + 18, f"LIVE · {card.title}"[:30], TEAL, 11, 1)
            vals = card.samples or (1.0,)
            hi = max(vals) or 1.0
            for idx, v in enumerate(vals[:14]):
                bh = max(4, int(34 * v / hi))
                scene.rect(cx + 12 + idx * 15, cy + 62 - bh, 10, bh, WARM if idx == len(vals[:14]) - 1 else TEAL, 2)
            mono(scene, cx + 10, cy + 78, card.vrel_query[:34], MUTED, 10)
        if self.page[-1].more or self.page[-1].end < len(e.tree) or e.top:
            height = bottom-top
            n = len(e.tree) or 1
            thumb = max(14, height*(self.page[-1].end-e.top)/n)
            y = top+min(height-thumb, height*e.top/n)
            scene.rect(box.x+box.w-7, y, 3, thumb, "475872", 1.5)
        scene.rect(box.x, bottom, box.w, 32, "172334")
        scene.rect(box.x, bottom, box.w, 1, RULE)
        if self.dialog:
            mono(scene, box.x+14, bottom+21, self.dialog.capitalize()+"  "+self.query+"▏", MOON, 13)
        else:
            pos = e.tree.position(e.point)
            label(scene, box.x+16, bottom+21, "Vesper" if self.note.endswith(".ves") else "Text", VIOLET, 12.5, 1)
            if box.w > 420:
                label(scene, box.x+85, bottom+21, "UTF-8", MUTED, 12)
            if box.w > 540:
                label(scene, box.x+149, bottom+21, "SumTree", MUTED, 12)
            status = f"Ln {pos.line+1}   Col {pos.column+1}"
            mono(scene, box.x+box.w-17-len(status)*cell(12), bottom+21, status, MUTED, 12)


def find(tree, text, start):
    """Stream the search through leaf edges and then wrap once."""
    if not text or len(text) > 240:
        return None
    for point, end in ((start, len(tree)), (0, min(len(tree), start+len(text)-1))):
        tail = ""
        for data in tree.parts(point, end):
            part = data.decode()
            joined = tail+part
            found = joined.find(text)
            if found >= 0:
                return point-len(tail)+found
            point += len(part)
            tail = joined[1-len(text):] if len(text) > 1 else ""
    return None

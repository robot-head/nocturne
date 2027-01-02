"""Astral profile timeline with a separate, compositor-only public inventory."""
import glass_chrome as ui
from glass_art import MOON, TEAL, circle, icon
from glass_grid import fit
from glass_manager import Rect
from keystone import Deck, HEADS, KEY, STORE

MINT = "5cdeb4"


class Keystone:
    label, icon, accent = "Keystone", "key", MINT
    domain = "@nocturne/keystone"

    def __init__(self, runtime):
        self.model = Deck(runtime)
        self.active = False
        self.top = self.page = 0
        self.rows = 1
        self.targets = []

    @property
    def provenance(self):
        return MINT if self.model.serial else TEAL

    @property
    def note(self):
        return "Read only"

    def open(self):
        self.active = True
        self.model.next_check = 0
        self.poll()

    def hide(self):
        self.model.forget()
        self.active = False
        self.top = self.page = 0

    def poll(self):
        return self.active and self.model.refresh()

    def version(self):
        self.model.sync()
        return self.model.sequence

    def has_selection(self):
        return False

    def insert(self, text):
        pass

    def badge(self):
        self.model.sync()
        rows = [s for bit, s in ((STORE, "store:heads"), (KEY, "vault:public"))
                if self.model.mask & bit]
        return "["+(" | ".join(rows) or "store:none")+"]"

    def offer_label(self):
        return "Read only   /   Clipboard disabled"

    def key(self, key, ctrl=False, shift=False):
        m = self.model
        if key in ("left", "right", "tab"):
            offset = -1 if key == "left" or key == "tab" and shift else 1
            self.select(HEADS[(HEADS.index(m.slot)+offset) % len(HEADS)])
        elif key in ("up", "down", "pageup", "pagedown", "home", "end"):
            self.scroll({"up": -1, "down": 1, "pageup": -self.rows, "pagedown": self.rows,
                         "home": -128, "end": 128}[key])
        elif key == "r":
            self.select(m.slot)

    def select(self, slot):
        self.model.forget()
        self.top = 0
        self.model.slot = slot
        self.targets.clear()
        self.poll()

    def scroll(self, amount):
        if self.model.head:
            self.top = max(0, min(self.top+amount, len(self.model.head["delta"])-self.rows))
            self.model.sequence += 1

    def pointer(self, phase, x, y, **_):
        if phase == "down":
            for box, slot in self.targets:
                if box.has(x, y):
                    self.select(slot)
                    break

    def card(self, scene, r, item, now):
        color = MINT if now else ui.MUTED
        ui.inset(scene, r, "14272b" if now else "151f2b", "27544d" if now else ui.RULE, 10)
        x, y = r.x+16, r.y+23
        circle(scene, x+4, y-5, 4, color)
        title = "Current" if now else "Previous"
        ui.label(scene, x+19, y, title, color, 12, 1)
        if not item:
            ui.label(scene, x, y+27, "No selection", ui.FAINT, 14)
            return
        number = "#"+str(item["number"])
        ui.mono(scene, r.x+r.w-16-len(number)*8, y, number, MOON, 13)
        ui.mono(scene, x, y+27, fit(item["name"], (r.w-30)//9), MOON, 14)
        if r.h >= 94:
            text = "v"+item["version"]+"    /    "+str(item["packages"])+" in closure"
            ui.label(scene, x, y+48, fit(text, (r.w-30)//7), ui.MUTED, 12.5)
        if r.h >= 144:
            for i, (title, field) in enumerate((("BLAKE3", "root"), ("Issuer", "publisher"))):
                ui.label(scene, x, y+76+i*21, title, ui.MUTED, 12)
                ui.mono(scene, x+65, y+76+i*21, fit(item[field].hex(), (r.w-95)//8), ui.TEXT, 12)

    def paint(self, s, r, focus, clock):
        m = self.model
        m.sync()
        self.targets.clear()
        x, y, right = r.x+17, r.y, r.x+r.w-17
        if not m.mask & STORE:
            icon(s, "key", x+3, y+34, 39, MINT)
            ui.label(s, x+60, y+48, "Public identities" if m.mask & KEY else "No service granted", MOON, 16, 1)
            hint = "Press F12 to view public IDs" if m.mask & KEY else "Start with --store or --vault"
            ui.label(s, x+60, y+73, hint, ui.MUTED, 13)
            return
        wide = r.w >= 680
        tab = (right-x)//len(HEADS)
        for i, slot in enumerate(HEADS):
            title = slot if wide else ("System", "Cache", "Fault", "Poly", "Sched")[i]
            b = Rect(x+tab*i, y+11, tab-3, 27)
            self.targets.append((b, slot))
            if slot == m.slot:
                s.rect(b.x, b.y, b.w, b.h, "1c3938", 7)
            size = 12.5 if wide else 11
            ui.label(s, b.x+b.w/2-len(title)*size*.303, y+29, title,
                     MINT if slot == m.slot else ui.MUTED, size, 1)
        head = m.head
        if not head:
            ui.label(s, x, y+81, m.error or "Reading signed profile…", ui.MUTED, 14)
            return
        h = 148 if r.h >= 426 and wide else 94 if r.h >= 300 else 64
        w = (right-x-12)//2
        self.card(s, Rect(x, y+53, w, h), head["previous"], False)
        self.card(s, Rect(x+w+12, y+53, w, h), head["current"], True)
        top = y+53+h
        if r.h < 190:
            ui.label(s, x, top+26, "Expand to compare capabilities", ui.MUTED, 13)
            return
        text = f'{head["arch"]}    /    Epoch {head["epoch"]}'
        ui.mono(s, x, top+26, text, ui.MUTED, 12)
        if head["roots"]:
            seal = f'Logos42    /    {head["roots"]} roots'
        elif head["live"]:
            seal = "Admission replayed   /   No Logos42 seal"
        else:
            seal = "No live proof"
        size = 12 if wide else 11
        seal = fit(seal, max(9, (right-x-len(text)*8-12)//8))
        ui.mono(s, right-len(seal)*ui.cell(size), top+26, seal, MINT if head["roots"] else ui.MUTED, size)
        if r.h < 233:
            return
        s.rect(x, top+40, right-x, 1, ui.RULE)
        ui.label(s, x, top+65, "Capabilities in the closure", MOON, 14, 1)
        if wide:
            ui.mono(s, right-264, top+65, "+ added     − removed     = kept", ui.MUTED, 12)
        bottom = r.y+r.h
        if r.h >= 300:
            bottom -= 37
            s.rect(x, bottom, right-x, 1, ui.RULE)
            text = "Tab   Profile     R   Refresh"
            if m.mask & KEY:
                text += "     F12   Key IDs"
            ui.label(s, x, bottom+23, text, ui.MUTED, 12)
        self.rows = max(1, (bottom-top-78)//28)
        entries = head["delta"]
        if not entries:
            ui.label(s, x, top+94, "No capabilities", ui.MUTED, 13)
        self.top = max(0, min(self.top, len(entries)-self.rows))
        for i, (op, value) in enumerate(entries[self.top:self.top+self.rows]):
            line = top+95+28*i
            color = {"+": MINT, "−": ui.WARM, "=": ui.MUTED}[op]
            s.rect(x, line-16, 25, 21, color+"1a", 5)
            ui.mono(s, x+8, line, op, color, 14)
            ui.mono(s, x+39, line, value, MOON, 13.5)

    def attention(self, seat, owner):
        self.page = 0
        self.model.redact()
        if self.active and seat.xray and seat.focus.owner == owner:
            self.model.reveal(seat.focus)

    def trusted(self, seat, owner):
        serial = seat.focus.serial if seat.focus.owner == owner else 0
        return self.model.authorized(serial, seat.xray)

    def step(self, key):
        if key in ("pageup", "left", "up"):
            self.page = max(0, self.page-1)
        elif key in ("pagedown", "right", "down"):
            self.page += 1

    def inventory(self, s):
        # Called by the compositor only, after its regular layer cache.
        m = self.model
        keys = m.keys or ()
        per_page = min(10, max(1, (s.height-238)//34))
        pages = max(1, (len(keys)+per_page-1)//per_page)
        self.page = min(self.page, pages-1)
        w = min(s.width-56, 732)
        h = 152+34*max(1, min(len(keys), per_page))
        r = Rect((s.width-w)//2, (s.height-h)//2, w, h)
        s.rect(0, 28, s.width, s.height-28, "030b15c4")
        ui.shadow(s, r, 14)
        ui.inset(s, r, "0b1d25", MINT, 14, 2)
        x, y = r.x+23, r.y
        icon(s, "key", x, y+19, 25, MINT, 2)
        ui.label(s, x+38, y+39, "Keystone    /    Public key IDs", MINT, 16, 1)
        ui.label(s, x, y+67, "ML-DSA-65   +   ML-KEM-768      /      Key labels hidden", ui.MUTED, 13)
        s.rect(x, y+81, w-46, 1, ui.RULE)
        if not keys:
            text = m.warning or ("Reading provider…" if m.request else "No keys registered")
            ui.label(s, x, y+109, text, ui.MUTED, 13)
        for i, value in enumerate(keys[self.page*per_page:(self.page+1)*per_page]):
            line = y+109+34*i
            ui.mono(s, x, line, value.hex(), MOON, 12.8)
            if w >= 714 and m.head and m.head["current"] and m.head["current"]["publisher"] == value:
                ui.label(s, x+517, line, "Current publisher", MINT, 12, 1)
        tail = f'Esc   Hide       Up / Down   Page     {self.page+1} / {pages}'
        ui.label(s, x, y+h-21, tail, ui.MUTED, 12.5)

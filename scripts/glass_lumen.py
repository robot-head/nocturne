"""Lumen desktop client. Address field and provenance stay outside page ink."""
from subprocess import SubprocessError

from glass_art import MOON, TEAL, icon
from glass_chrome import BODY, FAINT, GREEN, MUTED, RULE, TEXT, WARM, cell, inset, label, mono
from glass_constellation import DomainKind
from glass_manager import Rect
from glass_render import Scene
from glass_terminal import printable
from lumen_client import Browser
from lumen_frames import START

ACCENT = "67dbc6"
LOCATION = 50
FOOT = 28


class LumenApp:
    label, domain, icon, accent = "Lumen", "@nocturne/lumen", "lumen", ACCENT
    domain_kind = DomainKind.LUMEN_WEB

    def __init__(self, wallet, args):
        self.browser = Browser(wallet, args)
        self.view = self.address = self.drag = self.press = None
        self.editing = self.all_text = False
        self.show_capsules = False
        self.extracted_doc = ""
        self.url = self.message = ""
        self.point = self.start = self.shift = 0
        self.revision = 1
        self.buttons = {}
        self.last_site = ""

    def open(self, address=START):
        if not self.browser.root:
            self.browser.open(address)
            self._reset()

    def close(self):
        self.browser.close()

    @property
    def note(self):
        if self.browser.busy:
            return "Loading…"
        root = self.browser.root
        return printable(root.page.title)[:72] if root else ""

    def badge(self):
        if not self.browser.root:
            return "Lumen   No page open"
        site = self.browser.root
        if site.origin.startswith("https://"):
            detail = "TLS verified"
        elif site.origin.startswith("http://"):
            detail = "Loopback HTTP"
        elif site.origin.startswith("oxbow:"):
            detail = "Read only"
        else:
            detail = "Local"
        return f"{detail}   {printable(site.origin)}"

    def touch(self):
        self.revision += 1

    def version(self):
        return self.revision+self.browser.stamp

    def _reset(self):
        self.press = self.drag = None
        self.last_site = ""
        self.editing = self.all_text = False
        self.url = self.browser.root.address
        self.start = self.point = len(self.url)
        self.touch()

    def poll(self):
        if self.browser.poll():
            self._reset()
            return True
        return False

    def select_url(self):
        self.browser.dismiss()
        self.all_text, self.editing = False, True
        self.start, self.point = 0, len(self.url)
        self.touch()

    def has_selection(self):
        return self.all_text or self.editing and self.start != self.point

    def selection(self, at):
        if at != self.version() or not self.has_selection():
            return ""
        if self.all_text:
            return self.browser.root.page.text()[:65536]
        return self.url[min(self.start, self.point):max(self.start, self.point)]

    def paste(self, document):
        return self.insert(document.text)

    def insert(self, text):
        if not self.editing or self.browser.busy or type(text) is not str:
            return False
        if not text.isascii() or printable(text) != text:
            return False
        a, b = sorted((self.start, self.point))
        if len(self.url)+len(text)-(b-a) > 8192:
            return False
        self.url = self.url[:a]+text+self.url[b:]
        self.point = self.start = a+len(text)
        self.touch()
        return True

    def key(self, key, ctrl, shift):
        b = self.browser
        if key == "escape":
            b.stop()
            self._reset()
        elif ctrl and key == "l":
            self.select_url()
        elif ctrl and key == "b":
            self.show_capsules = not self.show_capsules
        elif ctrl and key == "e" and b.root:
            self.extracted_doc = b.root.page.text()[:65536]
            self.all_text = True
            self.message = f"Extracted {len(self.extracted_doc)} B zero-JS WorkspaceDoc (F12 to transfer)"
        elif ctrl and key == "r":
            b.history_step(0)
        elif ctrl and key == "h":
            b.direct(START)
        elif ctrl and key == "a":
            if self.editing:
                self.select_url()
            else:
                self.all_text = True
        elif self.editing:
            if key == "return":
                b.direct(self.url)
                self._reset()
            elif key in ("left", "right", "home", "end"):
                amount = {"left": -1, "right": 1, "home": -8192, "end": 8192}[key]
                self.point = max(0, min(len(self.url), self.point+amount))
                if not shift:
                    self.start = self.point
            elif key in ("backspace", "delete"):
                if self.start == self.point:
                    direction = -1 if key == "backspace" else 1
                    self.start = max(0, min(len(self.url), self.point+direction))
                self.insert("")
        elif self.view:
            if key in ("home", "end"):
                b.root.seek(0 if key == "home" else b.root.page.height, self.view.h)
            elif key in ("pageup", "pagedown", "up", "down"):
                self.scroll({"pageup": -self.view.h//22, "pagedown": self.view.h//22,
                             "up": -1, "down": 1}[key])
        self.touch()

    def scroll(self, amount, pointer=None):
        if self.view and self.browser.root:
            root, height = self.browser.root, self.view.h
            if pointer and self.view.has(*pointer):
                x, y = pointer
                view, _ = self.browser.host.pick(self.view.w, self.view.h, x-self.view.x, y-self.view.y)
                if view.site.page.height > view.height:
                    root, height = view.site, view.height
            root.seek(root.scroll+amount*22, height)
            self.touch()

    def _locate(self, x):
        return min(len(self.url), max(0, round((x-self.address.x-32)/cell(14))+self.shift))

    def pointer(self, phase, x, y, *, ctrl=False, shift=False):
        if not self.view:
            return
        b = self.browser
        self.touch()
        if phase == "down":
            self.press = self.drag = None
            self.all_text = False
            if self.address.has(x, y):
                if not self.editing:
                    self.select_url()
                else:
                    self.point = self._locate(x)
                    if not shift:
                        self.start = self.point
                    self.drag = self.start
                return
            if self.editing:
                self._reset()
            for name, rect in self.buttons.items():
                if rect.has(x, y):
                    if name == "home":
                        b.direct(START)
                    elif name == "stop":
                        b.stop()
                    else:
                        b.history_step({"back": -1, "forward": 1, "reload": 0}[name])
                    return
            if self.view.has(x, y) and not b.busy:
                self.press = (x, y, b.stamp)
        elif self.drag is not None:
            self.point = self._locate(x)
            if phase == "up":
                self.drag = None
        elif phase == "up" and self.press and self.view.has(x, y):
            a, c, stamp = self.press
            self.press = None
            if abs(x-a)+abs(y-c) <= 5 and stamp == b.stamp:
                view, href = b.host.pick(self.view.w, self.view.h, x-self.view.x, y-self.view.y)
                self.last_site = view.site.origin if view.site is not b.root else ""
                b.follow(view, href)
                if b.pending:
                    self.message = "Cross-origin link    F12 to review    Esc to decline"

    def _toolbar(self, scene, rect, active, clock):
        b = self.browser
        scene.rect(rect.x, rect.y, rect.w, LOCATION, "172535")
        x, y = rect.x+9, rect.y+10
        self.buttons = {}
        for name, enabled in (("back", b.index > 0), ("forward", b.index+1 < len(b.history)),
                              ("stop" if b.busy else "reload", True)):
            self.buttons[name] = Rect(x, y, 30, 30)
            icon(scene, "close" if name == "stop" else name, x+6, y+6, 18, MOON if enabled else FAINT, 1.6)
            x += 32
        x += 5
        self.address = r = Rect(x, y-1, rect.x+rect.w-x-51, 32)
        inset(scene, r, "0c1722", TEAL if self.editing else RULE, 8)
        self.buttons["home"] = Rect(r.x+r.w+7, y, 34, 30)
        icon(scene, "lumen", r.x+r.w+14, y+5, 20, ACCENT, 1.6)
        secure = b.root.address.startswith("https://") and not self.editing
        icon(scene, "lock" if secure else "search" if self.editing else "layers",
             x+9, y+7, 16, GREEN if secure else MUTED, 1.4)
        step = cell(14)
        cols = max(1, int((r.w-46)/step))
        self.shift = max(0, self.point-cols+1) if self.editing else 0
        with scene.clip(r.x+30, r.y+2, r.w-36, r.h-4):
            if self.editing and self.start != self.point:
                a, c = sorted((self.start, self.point))
                a, c = max(a, self.shift), min(c, self.shift+cols)
                if a < c:
                    scene.rect(x+32+(a-self.shift)*step, y+4, (c-a)*step, 22, "214761", 2)
            mono(scene, x+32, y+20, printable(self.url[self.shift:self.shift+cols]), TEXT, 14)
            if self.editing and active and clock:
                scene.rect(x+32+(self.point-self.shift)*step, y+6, 1.4, 18, TEAL)

    def _capsule_tree(self, scene, rail):
        b = self.browser
        scene.rect(rail.x, rail.y, rail.w, rail.h, "0e1824")
        scene.rect(rail.x + rail.w - 1, rail.y, 1, rail.h, RULE)
        label(scene, rail.x + 12, rail.y + 22, "ORIGIN CAPSULES", ACCENT, 11, 1)
        origins = []
        if b.root:
            origins.append((b.root.origin, 24, 0.32))
        for i, item in enumerate(b.history[-5:]):
            origin = item if isinstance(item, str) else getattr(item, "origin", str(item))
            if all(o[0] != origin for o in origins):
                origins.append((origin, 12 + i * 4, 0.14 + i * 0.05))
        for idx, (origin, ram_mib, fuel) in enumerate(origins[:6]):
            ry = rail.y + 36 + idx * 46
            if ry + 42 > rail.y + rail.h:
                break
            inset(scene, Rect(rail.x + 8, ry, rail.w - 16, 40), "142333", ACCENT if idx == 0 else RULE, 6)
            mono(scene, rail.x + 14, ry + 16, printable(origin)[:20], MOON if idx == 0 else TEXT, 10.5)
            mono(scene, rail.x + 14, ry + 32, f"{ram_mib} MiB · Fuel {int(fuel*100)}%", MUTED, 10)

    def paint(self, scene, rect, active, clock):
        b = self.browser
        if not b.root:
            return
        self._toolbar(scene, rect, active, clock)
        rail_w = 188 if self.show_capsules and rect.w >= 540 else 0
        if rail_w:
            self._capsule_tree(scene, Rect(rect.x, rect.y+LOCATION, rail_w, rect.h-LOCATION-FOOT))
        self.view = view = Rect(rect.x+rail_w, rect.y+LOCATION, rect.w-rail_w, rect.h-LOCATION-FOOT)
        b.width = view.w
        page = Scene(scene.width, scene.height)
        failed = False
        try:
            b.host.paint(page, view)
            scene.extend(page, max_commands=6000, max_text=96000)
        except (OSError, ValueError, SubprocessError):
            failed = True
            scene.rect(view.x, view.y, view.w, view.h, BODY)
            label(scene, view.x+18, view.y+35, "Page exceeds display limits", WARM)
        if self.all_text:
            scene.rect(view.x, view.y, view.w, view.h, "3589d82b")
        full = b.root.page.height
        if full > view.h:
            bar = max(18, view.h*view.h/full)
            y = view.y+(view.h-bar)*b.root.scroll/(full-view.h)
            scene.rect(view.x+view.w-6, y, 4, bar, "4f7381aa", 2)
        bottom = view.y+view.h
        scene.rect(rect.x, bottom, rect.w, FOOT, "182634")
        status = "Page declined" if failed else b.error
        if b.busy:
            status = "Loading…"
        elif b.pending:
            status = "F12   Review cross-origin link"
        color = WARM if status else MUTED
        title = status or ("Frame   "+self.last_site if self.last_site else self.badge())
        with scene.clip(rect.x+13, bottom, max(40, rect.w-170), FOOT):
            mono(scene, rect.x+14, bottom+18, printable(title)[:128], color, 12)
        if rect.w >= 380:
            mono(scene, rect.x+rect.w-145, bottom+18, "Ctrl+L   Location", FAINT, 12)

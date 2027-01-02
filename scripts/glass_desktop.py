"""Hosted VesperGlass workspace, app routing, and presentation."""
from contextlib import ExitStack
from datetime import datetime
from time import monotonic

import glass_chrome as ui
from display import Plane
from glass_art import emblem
from glass_clock import Clock
from glass_cartograph import Cartograph
from glass_console import ConsoleApp
from glass_folio import FolioApp
from glass_input import Gesture, Seat
from glass_keystone import Keystone
from glass_lumen import LumenApp
from glass_loupe import Loupe
from glass_lens import Preferences
from glass_manager import HEADER, SPACES, Manager, Rect
from glass_observatory import Observatory
from glass_planes import Picker
from glass_render import Renderer, Scene
from glass_shell import Shell
from glass_terminal import Console, printable
from glass_views import Change, Tree, View
from identity import open_wallet
from loupe import TYPES
from lumen_media import MAX_FRAME
from observatory import Sampler
from wallet import RO, relative

CONDUIT, FOLIO, LUMEN = 2, 3, 4
CARTOGRAPH, OBSERVATORY, KEYSTONE, LOUPE = 5, 6, 7, 8
LINUX = 9
APPS = {"cartograph": CARTOGRAPH, "glassterm": CONDUIT, "folio": FOLIO, "lumen": LUMEN,
        "observatory": OBSERVATORY, "keystone": KEYSTONE, "loupe": LOUPE}


class Desktop:
    def __init__(self, args, width, height):
        self.views = Tree()
        self._cache = {}
        self._held = set()
        self._background = None
        self.mouse = self.drag = None
        self.quit = False
        self.pending = True
        self.status, self.expires = "", 0
        self.stamp = {}
        self.epoch = {}
        self.connections = {}
        self.inspector = None
        self.review_owner = FOLIO
        self.deferred = bool(getattr(args, "stage", None))
        self.shell = Shell()
        self.preferences = Preferences(getattr(args, "lens_state", None))
        self.review_frame = self.visible_review = None
        self.linux_frame = None
        self.host_active = True
        self.apps = {}
        self._minute = None
        with ExitStack() as stack:
            self.wallet = stack.enter_context(open_wallet(args))
            stack.callback(self._drop_review)
            seat = stack.enter_context(Seat())
            self.picker = stack.enter_context(Picker())
            self.desk = Manager(seat, width, height, tiled=True)
            self.console = stack.enter_context(Console(self.wallet, args, connections=self.facts))
            self.apps[CONDUIT] = ConsoleApp(self.console, self.preferences, open_source=self._compiler_source)
            atelier = getattr(args, "atelier", False)
            self.apps[FOLIO] = FolioApp(self.wallet, args.file, atelier=atelier,
                                        trace=getattr(args, "chronicle", None))
            stack.callback(self.apps[FOLIO].close)
            self.apps[LUMEN] = LumenApp(self.wallet, args)
            stack.callback(self.apps[LUMEN].close)
            self.apps[CARTOGRAPH] = Cartograph(self.wallet, self.preferences, self.launch)
            self.apps[OBSERVATORY] = Observatory(Sampler(self.console))
            self.apps[KEYSTONE] = Keystone(self.console.runtime)
            stack.callback(self.apps[KEYSTONE].model.close)
            self.apps[LOUPE] = Loupe()
            stack.callback(self.apps[LOUPE].close)
            self.show(FOLIO)
            self.show(CONDUIT)
            if args.file or atelier:
                self.desk.focus(FOLIO)
            if atelier:
                self.desk.maximize(FOLIO)
            if getattr(args, "url", None):
                self.apps[LUMEN].open(args.url)
                self.show(LUMEN)
            if getattr(args, "review", None) is not None:
                from atelier_review import Review
                from glass_review import Inspector
                draft = stack.enter_context(Review(self.wallet, args.review))
                self.inspector = Inspector(draft)
                if not self.deferred:
                    self.desk.focus(FOLIO)
                    if not self.desk.windows[FOLIO].zoom:
                        self.desk.maximize(FOLIO)
                    self.attention()
            self.apps[CONDUIT].start()
            if getattr(args, "loupe", None):
                app = self.apps[LOUPE]
                app.source_file(args.loupe, getattr(args, "ink", None))
                if getattr(args, "capture", None):
                    app.poll(wait=True)
                self.show(LOUPE)
                if not getattr(args, "app", None):
                    self.desk.maximize(LOUPE)
            if getattr(args, "linux_window", None):
                from glass_linux import LinuxWindow
                capture = (getattr(args, "linux_frame", None) or 1) if getattr(args, "capture", None) else None
                guest = LinuxWindow(args.linux_window, getattr(args, "linux_arg", ()), capture=capture,
                                    interactive=getattr(args, "linux_input", False))
                stack.callback(guest.close)
                self.apps[LINUX] = guest
                self.show(LINUX)
            if getattr(args, "app", None) and not self.desk.seat.xray:
                owner = LINUX if args.app == "linux" else APPS[args.app]
                self.show(owner)
                if owner == KEYSTONE and getattr(args, "capture", None):
                    self.apps[KEYSTONE].model.refresh(wait=True)
                if not self.desk.windows[owner].zoom:
                    self.desk.maximize(owner)
            self._stack = stack.pop_all()

    def facts(self):
        return {"desktop": "VesperGlass (Vello, hosted)", "ide": "Atelier / Folio", **self.connections}

    def _initial(self, owner):
        width, height = self.desk.width, self.desk.height
        a = self.desk.arena
        cx, cy = width//2, a.y+a.h//2
        if owner == CONDUIT:
            w = min(884, max(708, round(width*.52)))
            line = round(min(14, max(12, (w-41)/ui.cell(99)))*1.47)
            h = min(a.h, 120+21*line)
            x = min(round(width*.035), (width-w)//2)
            return Rect(x, cy-h//2, w, h)
        if owner == FOLIO:
            w = min(805, max(540, round(width*.40)))
            h = min(a.h, 660)
            return Rect(width-w-round(width*.035), cy-h//2, w, h)
        w, h = min(a.w, 1060), min(a.h, 760)
        return Rect(cx-w//2, cy-h//2, w, h)

    def _compiler_source(self, source):
        current = self.console.runtime.wallet
        if current.rights & RO != RO:
            raise ValueError("The source directory grant has expired")
        key, version, start, end = source.resolve(current)
        name = key.decode()
        if printable(name) != name:
            raise ValueError("The source filename is not displayable")
        folio = self.apps[FOLIO]
        with current._at(key, RO) as (volume, target):
            with volume.pinned(target, version.inode):
                if folio.wallet.read_version(key) != version:
                    raise ValueError("The compiler input has changed")
                folio.open_file(name)
                folio.editor.select(start, end)
        self.show(FOLIO)

    def show(self, owner):
        if owner not in self.apps:
            raise KeyError("unknown application")
        if owner == LUMEN:
            self.apps[LUMEN].open()
            self.connections["browser"] = "Lumen (origin capsules, Vello)"
        elif owner in (CARTOGRAPH, OBSERVATORY, KEYSTONE):
            self.apps[owner].open()
        elif owner == LINUX and owner not in self.desk.windows:
            self.apps[owner].open()
        if owner in self.desk.windows:
            self.desk.focus(owner)
        else:
            self.desk.open(owner, self._initial(owner))
        self.desk.windows[owner].lens = getattr(self.apps[owner], "lens", None)
        self.changed(owner)

    def sync_linux(self):
        if LINUX in self.apps:
            self.apps[LINUX].focus(self.host_active and self.desk.front == LINUX
                                   and not self.desk.seat.xray and not self.shell.panel
                                   and LINUX not in self._held)

    def changed(self, owner=None):
        self.sync_linux()
        if self.desk.front != CARTOGRAPH or self.drag is None:
            self.apps[CARTOGRAPH].brush = None
        self.pending = True
        if owner:
            self.epoch[owner] = self.epoch.get(owner, 0)+1

    def hint(self, text):
        self.status, self.expires = printable(text)[:128], monotonic()+3.5
        self.changed()

    def _app(self, fn, *args, **kwargs):
        result = None
        try:
            result = fn(*args, **kwargs)
            app = self.apps.get(self.desk.front)
            if getattr(app, "message", ""):
                self.hint(app.message)
                app.message = ""
        except (ValueError, OSError, IndexError) as err:
            self.hint(str(err))
        self.changed(self.desk.front)
        return result

    def resize(self, width, height):
        self.visible_review = None
        self.shell.targets.clear()
        self.desk.resize(width, height)
        self._background = None
        self._cache.clear()
        self.drag = None
        self.changed()

    @property
    def animating(self):
        app = self.apps.get(LINUX)
        return bool(app and app.active and not app.paused and not self.desk.seat.xray
                    and LINUX in self.desk.visible())

    def tick(self):
        for k, app in self.apps.items():
            if k in (OBSERVATORY, KEYSTONE) and k not in self.desk.windows:
                if app.active:
                    app.hide()
                continue
            if app.poll() and k in self.desk.visible():
                self.changed(k)
        if self.console.runtime.exit and CONDUIT in self.desk.windows:
            self.desk.hide(CONDUIT, close=True)
            self.changed()
        if self.status and monotonic() > self.expires:
            self.status = ""
            self.changed()
        if self._minute != datetime.now().minute:
            self.changed()
        return self.pending

    def attention(self):
        self.shell.close()
        if self.desk.seat.xray:
            self.apps[LUMEN].browser.dismiss()
            self._drop_review()
        elif self.inspector:
            self.show(self.review_owner)
        self.visible_review = None
        self.drag = None
        self.status = ""
        self.desk.transfer(Gesture.ATTENTION, self.apps)
        self.apps[KEYSTONE].attention(self.desk.seat, KEYSTONE)
        self.changed()

    def _drop_review(self):
        if self.inspector:
            self.inspector.review.close()
            self.inspector = None

    def _stage_rename(self, prefix):
        from cartograph_rename import Rename
        from glass_review import Inspector
        if self.inspector:
            raise ValueError("Review or drop the already staged draft with F12")
        if self.desk.front != CARTOGRAPH or self.desk.seat.xray:
            raise ValueError("Focus the live directory to rename files")
        self.inspector = Inspector(Rename(self.apps[CARTOGRAPH].model, prefix))
        self.review_owner = CARTOGRAPH
        self.hint("Staged file moves. F12 to review or drop.")

    def review(self):
        d = self.desk
        if d.seat.xray and d.front == self.review_owner and self.inspector:
            return d.seat.focus, self.inspector.layout(d.width, d.height), d.width, d.height
        if d.seat.xray and d.front == LUMEN:
            action = self.apps[LUMEN].browser.review
            if action:
                return d.seat.focus, action, d.width, d.height
        return None

    def presented(self, ticket):
        self.visible_review = ticket if ticket == self.review() else None
        if self.visible_review and self.inspector:
            if self.desk.seat.preview(ticket[0], ticket[1].action):
                self.inspector.presented(ticket[1])
            else:
                self.visible_review = None

    def linux_presented(self, ticket):
        if (ticket is not None and LINUX in self.desk.visible() and LINUX not in self._held
                and not self.desk.seat.xray):
            self.apps[LINUX].presented(ticket)
            self.sync_linux()

    def _apply_edit(self, focus, page):
        panel = self.inspector
        app = self.apps[FOLIO]
        opened = relative(app.editor.name) if app.editor.name else None
        destination = panel.review.destination(opened)
        if destination and (app.editor.dirty or app.dialog):
            raise ValueError("An affected file has pending edits. Esc drops this draft.")
        try:
            head = panel.approve(self.desk.seat, focus, page)
        finally:
            if not panel.review.action:
                self.inspector = None
        if self.review_owner == CARTOGRAPH:
            client = self.apps[CARTOGRAPH]
            client.model.refresh()
            client.touch(first=True)
            if destination:
                app.editor.follow_move(destination)
                self.changed(FOLIO)
            client.message = f"Renamed {page.action.count} files in Oxbow generation {head}"
            return
        if not self.deferred or destination:
            app.open_file(destination or panel.review.files[0].name)
        app.message = f"Applied to Oxbow generation {head}"

    def _gesture(self, gesture):
        accepted = self._app(self.desk.transfer, gesture, self.apps)
        if isinstance(accepted, str):
            self.hint(accepted)
        elif accepted:
            self.hint("Selection offered" if gesture in (Gesture.DRAG, Gesture.COPY) else "Selection delivered")
        elif accepted is not None:
            self.hint("Choose selected text in one window and a different destination")

    def panel(self, name):
        self.drag = None
        if name == "reshape" and not getattr(self.apps.get(self.desk.front), "lens", None):
            self.hint("The focused view has a fixed layout")
            return
        self.shell.open(name, self.desk)
        self.changed()

    def launch(self, action):
        self.changed()
        if not action:
            return
        self.shell.close()
        kind, value = action
        if kind == "space":
            self.desk.switch(value)
        elif kind == "rename":
            self._stage_rename(value)
        elif kind == "file":
            path, inode = value
            folio = self.apps[FOLIO]
            label = path.decode("utf-8")
            owner = LOUPE if label.lower().endswith(tuple(TYPES)) else FOLIO
            with folio.wallet._at(path, RO) as (volume, target):
                with volume.pinned(target, inode):
                    if owner == LOUPE:
                        data = volume.read(target)
                    else:
                        folio.open_file(label)
            if owner == LOUPE:
                self.apps[LOUPE].load(label, data)
            self.show(owner)
        elif kind == "reshape":
            self.panel("reshape")
        elif kind == "setting":
            owner, source, setting = value
            if self.desk.front != owner or getattr(self.apps[owner], "lens", None) is not source:
                self.hint("The selected view changed")
                return
            self._app(self.apps[owner].reshape, setting.mode, setting.detail, setting.toggle)
        elif kind == "overview":
            self.panel("overview")
        elif kind == "tile":
            self.desk.set_tiling(True)
        elif kind == "address":
            self.show(LUMEN)
            self._app(self.apps[LUMEN].browser.direct, value)
        elif kind == "command":
            if self.console.line or self.console.busy or self.console.runtime.exit:
                self.hint("GlassTerm needs an empty prompt")
                return
            self.show(CONDUIT)
            self._app(self.apps[CONDUIT].insert, value)
        elif kind == "application" and value in self.apps:
            if value == CONDUIT and self.console.runtime.exit:
                self.hint("Vesh has exited")
            else:
                self.show(value)

    def key(self, key, *, ctrl=False, shift=False, alt=False, meta=False):
        desk = self.desk
        if key == "f12":
            self.attention()
            return
        if self.review():
            if key == "escape":
                self.attention()
            elif self.inspector and self.inspector.step(key):
                self.visible_review = None
                self.changed()
            elif (key == "return" and ctrl and not (shift or meta or alt)
                  and self.visible_review == self.review()):
                focus, action, _, _ = self.visible_review
                self.visible_review = None
                if self.inspector:
                    self._app(self._apply_edit, focus, action)
                else:
                    self._app(self.apps[LUMEN].browser.approve, desk.seat, focus, action)
            return
        if not desk.seat.xray and (meta or (ctrl and alt)):
            desk.seat.advance()
            arrows = {"up": "k", "down": "j", "left": "h", "right": "l"}
            if key in ("k", "tab") and (key == "tab" or not shift):
                self.panel("palette" if key == "k" else "overview")
            elif key in ("h", "j", "k", "l") or key in arrows:
                self.shell.close()
                desk.navigate(arrows.get(key, key))
                self.changed()
            elif key == "t":
                self.launch(("tile", None))
            elif key == "m":
                self.panel("reshape")
            return
        if self.shell.panel:
            self.launch(self.shell.key(key, desk, self.apps))
            return
        if ctrl and shift and key in ("c", "v"):
            if desk.seat.xray:
                self._gesture(Gesture.COPY if key == "c" else Gesture.PASTE)
            else:
                self.hint("Press F12 to transfer selected text between windows")
            return
        desk.seat.advance()
        if (ctrl or alt) and key == "tab":
            desk.next()
            self.changed()
            return
        if desk.seat.xray:
            if key == "escape":
                self.attention()
            elif self.apps[KEYSTONE].trusted(desk.seat, KEYSTONE):
                self.apps[KEYSTONE].step(key)
                self.changed()
            return
        if alt and desk.front == LUMEN and key in ("left", "right"):
            self._app(self.apps[LUMEN].browser.history_step, -1 if key == "left" else 1)
            return
        if ctrl and key in tuple(str(i+1) for i in range(SPACES)):
            desk.switch(int(key)-1, move=shift)
            self.changed()
            return
        if ctrl and key == "q":
            self.request_quit()
            return
        if key == "f1":
            self.hint("Super+K  Find   Super+Tab  Overview   Ctrl+1–9  Spaces   F12  X-Ray   Ctrl+Q  Quit")
            return
        if desk.front:
            if desk.front == LINUX:
                self.sync_linux()
                if alt:
                    return
            if key == "f11":
                desk.maximize(desk.front)
                self.changed()
            else:
                self._app(self.apps[desk.front].key, key, ctrl, shift)

    def text(self, text):
        self.desk.seat.advance()
        if self.shell.panel:
            self.shell.text(text)
            self.changed()
            return
        if self.desk.front and not self.desk.seat.xray:
            self._app(self.apps[self.desk.front].insert, text)

    def scroll(self, x, y, amount):
        self.desk.seat.advance()
        if self.shell.panel:
            self.key("up" if amount < 0 else "down")
            return
        if not self.desk.seat.xray:
            hit = self.desk.layout((x, y)).hit
            if hit is not None:
                if hit.index in self.desk.children or hit.owner in self._held:
                    return
                if hit.owner == LUMEN:
                    self._app(self.apps[LUMEN].scroll, amount, (x, y))
                else:
                    self._app(self.apps[hit.owner].scroll, amount)
                self.changed(hit.owner)

    def _hover(self):
        if not self.mouse:
            return None
        for k, r in ui.dock_items(self.desk, self.apps):
            if r.has(*self.mouse):
                return "dock", k
        for k in reversed(self.desk.paintable()):
            r = self.desk.bounds(k)
            if r.has(*self.mouse):
                return next(((k, name) for name, b in ui.controls(r) if b.has(*self.mouse)), None)
        return None

    def _down(self, x, y, ctrl, shift, twice):
        d = self.desk
        if self.review():
            return
        if self.shell.panel:
            self.launch(self.shell.click(x, y))
            return
        if ui.shield(d.width).has(x, y) or (self.inspector and ui.tray(d.width).has(x, y)):
            self.attention()
            return
        if not d.seat.xray:
            if ui.palette(d.width).has(x, y):
                self.panel("palette")
                return
            if ui.overview(d.width).has(x, y):
                self.panel("overview")
                return
            for i, b in enumerate(ui.spaces(d.width)):
                if b.has(x, y):
                    d.switch(i, move=shift)
                    return
            for owner, r in ui.dock_items(d, self.apps):
                if r.has(x, y):
                    if d.front == owner:
                        d.hide(owner)
                    elif owner == CONDUIT and self.console.runtime.exit:
                        self.hint("Vesh has exited")
                    else:
                        self.show(owner)
                    return
        hit = d.layout((x, y)).hit
        if hit is None:
            return
        if hit.index in d.children:
            view, slot = d.children[hit.index]
            d.focus(view.target.owner)
            if view.target.owner in self._held:
                return
            if view.click(slot, x, y):
                d.shares.pop(view.target.owner)
            self.changed()
            return
        k = hit.owner
        d.focus(k)
        self.sync_linux()
        r = d.bounds(k)
        if k in self._held and y >= r.y+HEADER:
            return
        if d.seat.xray:
            offers = getattr(self.apps[k], "offers_plot", lambda: False)()
            if (offers or self.apps[k].has_selection()) and not d.seat.offer:
                self.drag = ("offer", k, x, y, r)
            return
        for name, b in ui.controls(r):
            if not b.has(x, y):
                continue
            if name == "maximize":
                d.maximize(k)
            else:
                d.hide(k, close=name == "close")
                if name == "close" and k == LUMEN:
                    self.apps[LUMEN].browser.stop()
                elif name == "close" and k == LINUX:
                    self.apps[LINUX].stop()
            return
        if y < r.y+HEADER:
            if twice:
                d.maximize(k)
            else:
                self.drag = ("move", k, x, y, r)
        elif x >= r.x+r.w-14 and y >= r.y+r.h-14:
            self.drag = ("resize", k, x, y, r)
        else:
            self.drag = ("select", k, x, y, r)
            extra = {"twice": twice} if k == CARTOGRAPH else {}
            self._app(self.apps[k].pointer, "down", x, y, ctrl=ctrl, shift=shift, **extra)

    def pointer(self, phase, x, y, *, ctrl=False, shift=False, twice=False):
        d = self.desk
        old = self._hover()
        x, y = max(0, min(d.width-1, x)), max(0, min(d.height-1, y))
        self.mouse = x, y
        if phase == "move" and not self.drag and d.front == LINUX:
            self.sync_linux()
            self.apps[LINUX].pointer(phase, x, y)
        if phase == "down":
            self.drag = None
            self.apps[CARTOGRAPH].brush = None
            d.seat.advance()
            self._down(x, y, ctrl, shift, twice)
        elif self.drag:
            action, k, origin_x, origin_y, r = self.drag
            dx, dy = x-origin_x, y-origin_y
            if k not in d.visible():
                self.drag = None
            elif action == "move":
                d.place(k, Rect(r.x+dx, r.y+dy, r.w, r.h))
            elif action == "resize":
                d.place(k, Rect(r.x, r.y, r.w+dx, r.h+dy))
            elif action == "select":
                self._app(self.apps[k].pointer, phase, x, y)
            elif action == "offer" and abs(dx)+abs(dy) >= 6:
                self._gesture(Gesture.DRAG)
                self.drag = "drop", k, origin_x, origin_y, r
                action = "drop"
            if action == "drop" and phase == "up":
                hit = d.layout((x, y)).hit
                if hit:
                    d.focus(hit.owner)
                self._gesture(Gesture.DROP)
        elif phase != "down" and old == self._hover():
            return
        if phase == "up":
            self.drag = None
        self.changed()

    def request_quit(self):
        if self.apps[FOLIO].editor.dirty and self.status != "Unsaved Folio changes. Quit again to discard.":
            self.hint("Unsaved Folio changes. Quit again to discard.")
            return
        self.quit = True

    def scene(self, *, now=None, cursor=True):
        d = self.desk
        inventory = self.apps[KEYSTONE].trusted(d.seat, KEYSTONE)
        frame = Scene(d.width, d.height, ui.INK)
        if self._background is None:
            self._background = Scene(d.width, d.height)
            ui.wallpaper(self._background)
        frame.extend(self._background)
        for owner, window in d.windows.items():
            window.lens = getattr(self.apps[owner], "lens", None)
        layout = d.layout()
        # The hosted sink has one primary plane. Never advertise display
        # overlays merely because a window happens to be aligned.
        plan = self.picker.plan(layout, xray=d.seat.xray)
        hover = self._hover()
        children = {view.target.owner: (view, rect) for view, rect in d.children.values()}
        views = []
        for p in plan.primary:
            if p.index in d.children:
                continue
            k = p.owner
            app = self.apps[k]
            stamp = (self.epoch.get(k, 0), app.version(), d.front == k, d.seat.xray, d.tiling[d.space],
                     children[k][0].revision if k in children else None,
                     hover[1] if hover and hover[0] == k else None, cursor and d.front == k)
            prev, number = self.stamp.get(k, (None, 0))
            self.stamp[k] = stamp, number+(prev != stamp)
            views.append(View(k, d.windows[k].identity.serial, 0, k, self.stamp[k][1],
                              (p.x, p.y, p.width, p.height)))
        self.damage = self.views.reconcile(views)
        cache = {}
        for widget in self.views.widgets:
            k = widget.view.owner
            layer = self._cache.get(k)
            if layer is None or widget.change != Change.REUSE:
                layer = Scene(d.width, d.height)
                ui.window(layer, d.bounds(k), self.apps[k], focus=d.front == k, xray=d.seat.xray,
                          tiled=d.tiling[d.space],
                          child=children.get(k),
                          mouse=self.mouse if hover and hover[0] == k else None, clock=cursor)
            cache[k] = layer
        # NVG1 has one aggregate frame budget, including image headers.
        # Keep the focused layer first in line. Dimmed windows cannot
        # silently consume the foreground viewer's entire image allowance.
        held = set()
        remaining = MAX_FRAME
        for k in sorted(reversed(cache), key=lambda key: key != d.front):
            if cache[k].image_bytes > remaining:
                held.add(k)
            else:
                remaining -= cache[k].image_bytes
        self.damage += len(self._held ^ held)
        self._held = held
        for k, layer in cache.items():
            if k in held:
                ui.window(frame, d.bounds(k), self.apps[k], focus=False, xray=d.seat.xray,
                          mouse=None, clock=False, tiled=d.tiling[d.space], media_held=True)
            else:
                frame.extend(layer)
        self._cache = cache
        self.linux_frame = (self.apps[LINUX].ticket()
                            if LINUX in cache and LINUX not in held and not d.seat.xray else None)
        if not cache:
            size = min(288, d.height//2)
            emblem(frame, (d.width-size)//2, (d.height-size)//2-22, size, ui.INK)
        now = now or datetime.now().astimezone()
        self._minute = now.minute
        action = self.inspector.review.action if self.inspector else None
        ui.bar(frame, d, self.apps, now, staged=action)
        ui.dock(frame, d, self.apps, self.mouse)
        self.review_frame = self.review()
        if inventory and not self.review_frame and self.apps[KEYSTONE].trusted(d.seat, KEYSTONE):
            self.apps[KEYSTONE].inventory(frame)
        elif d.seat.xray and not self.review_frame:
            message = "X-Ray   Ctrl+Shift+C  Copy    Ctrl+Shift+V  Paste    Esc  Return"
            ui.hint(frame, self.status or message, trusted=True)
        elif self.status and not self.review_frame:
            ui.hint(frame, self.status)
        if self.shell.panel:
            self.shell.paint(frame, d, self.apps)
        paint = self.inspector.paint if self.inspector else ui.review
        if self.review_frame and not paint(frame, self.review_frame[1]):
            self.review_frame = None
        elif self.review_frame and self.inspector and self.status:
            # The review leaves at least 40 px above the diff. Keep
            # rejections legible without covering any text being approved.
            ui.mono(frame, 18, 23, self.status[:(d.width-36)//8], ui.WARM, 13)
        self.pending = False
        return frame

    def close(self):
        self._stack.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class Presenter:
    def __init__(self, *, plane=None):
        self.device = Renderer()
        self.plane = self.clock = None
        self._make_plane = plane or Plane

    def present(self, desktop, scanout, *, now=None, cursor=True):
        scene = desktop.scene(now=now, cursor=cursor)
        ticket = desktop.review_frame
        guest = getattr(desktop, "linux_frame", None)
        receipt = self.render(scene, desktop.desk.front, desktop.damage, scanout)
        if receipt is not None:
            desktop.presented(ticket)
            if guest is not None:
                desktop.linux_presented(guest)
        if receipt is None:
            desktop.pending = True
        return receipt

    def render(self, scene, focus, damage, scanout):
        batch = scene.finish()
        size = batch.width, batch.height
        first = not self.plane or size != (self.plane.width, self.plane.height)
        if first:
            if self.plane:
                self.plane.close()
            self.plane = self._make_plane(*size)
            self.clock = Clock()
        if self.clock.advance(focus, (1 << damage)-1) is None:
            # The first scanout is immediate. Subsequent requests coalesce
            # at the next VBlank, while the input queue stays responsive.
            if not first:
                return None
        return self.plane.present(lambda view: self.device.draw(batch, view),
                                  scanout, tick=self.clock.tick+1)

    def close(self):
        try:
            if self.plane:
                self.plane.close()
        finally:
            self.device.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

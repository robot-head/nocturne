"""Hosted VesperGlass Constellation workspace, app routing, and presentation."""
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from time import monotonic

import glass_chrome as ui
from display import Plane
from glass_art import emblem
from glass_cartograph import CartographApp
from glass_clock import Clock
from glass_console import ConsoleApp
from glass_constellation import FeedforwardTray, OmniPalette, PaletteItem, mason_tile_rects
from glass_folio import FolioApp
from glass_input import Gesture, Seat
from glass_keystone import KeystoneApp
from glass_loupe import LoupeApp
from glass_lumen import LumenApp
from glass_manager import HEADER, Manager, Rect
from glass_observatory import ObservatoryApp
from glass_planes import Picker
from glass_render import Renderer, Scene
from glass_terminal import Console, printable
from glass_views import Change, Tree, View
from identity import open_wallet

CONDUIT, FOLIO, LUMEN, CARTOGRAPH, OBSERVATORY, KEYSTONE, LOUPE = 2, 3, 4, 5, 6, 7, 8

PALETTE_ITEMS = (
    PaletteItem("open:cartograph", "Open Cartograph", "Semantic file explorer · Meridian lenses & Oxbow Gen slider", "App", "open:5"),
    PaletteItem("open:conduit", "Open Conduit (GlassTerm)", "Structured vesh & Crucible-Linux branch terminal", "App", "open:2"),
    PaletteItem("open:folio", "Open Folio / Atelier", "SumTree editor with Lense goals & live transclusions", "App", "open:3"),
    PaletteItem("open:lumen", "Open Lumen", "Origin-capsule browser with zero-JS extraction", "App", "open:4"),
    PaletteItem("open:observatory", "Open Observatory", "Nucleus CDT, IoReap DMA, M4/RTX 4090 & Aegis capsules", "App", "open:6"),
    PaletteItem("open:keystone", "Open Keystone", "ConstTime ML-KEM/ML-DSA keyring & Astral A/B boot timeline", "App", "open:7"),
    PaletteItem("open:loupe", "Open Loupe", "Zero-copy NVG1/NDF1 document canvas with CRDT ink pins", "App", "open:8"),
    PaletteItem("shell:tile", "Tile Constellation (MasonTile)", "Arrange visible windows into elastic spatial slots", "Layout", "tile"),
    PaletteItem("shell:overview", "Toggle Spatial Overview", "Zoom out to inspect all windows in this Constellation", "Layout", "overview"),
    PaletteItem("shell:transclude", "Transclude GlassTerm Plot → Folio", "Pin a live TIL1 ViewHolderCap card into Folio", "Malleable", "transclude"),
    PaletteItem("shell:tray", "Inspect Semisolate Tray", "Review staged FsSemisolate pills for X-Ray commit or rewind", "Trust", "tray"),
)


class Desktop:
    def __init__(self, args, width, height):
        self.views = Tree()
        self._cache = {}
        self._background = None
        self.mouse = self.drag = None
        self.quit = False
        self.pending = True
        self.status, self.expires = "", 0
        self.stamp = {}
        self.epoch = {}
        self.connections = {}
        self.inspector = None
        self.review_frame = self.visible_review = None
        self.tray = FeedforwardTray()
        self.palette = OmniPalette(PALETTE_ITEMS)
        self.overview = False
        self.inspecting_pill = False
        self.frame_ms = [4.1, 4.3, 4.0, 4.5, 4.2, 4.1, 4.4, 4.2]
        self.apps = {}
        self._minute = None
        with ExitStack() as stack:
            self.wallet = stack.enter_context(open_wallet(args))
            seat = stack.enter_context(Seat())
            self.picker = stack.enter_context(Picker())
            self.desk = Manager(seat, width, height)
            self.console = stack.enter_context(Console(self.wallet, args, connections=self.facts))
            self.apps[CONDUIT] = ConsoleApp(self.console)
            atelier = getattr(args, "atelier", False)
            self.apps[FOLIO] = FolioApp(self.wallet, args.file, atelier=atelier,
                                        trace=getattr(args, "chronicle", None))
            stack.callback(self.apps[FOLIO].close)
            self.apps[LUMEN] = LumenApp(self.wallet, args)
            stack.callback(self.apps[LUMEN].close)
            cwd = Path(args.cwd) if getattr(args, "cwd", None) else None
            self.apps[CARTOGRAPH] = CartographApp(self.wallet, cwd, tray=self.tray)
            self.apps[OBSERVATORY] = ObservatoryApp(self.wallet, tray=self.tray)
            self.apps[KEYSTONE] = KeystoneApp(self.wallet, tray=self.tray)
            self.apps[LOUPE] = LoupeApp(self.wallet)
            self.show(FOLIO)
            self.show(CONDUIT)
            if args.file or atelier:
                self.desk.focus(FOLIO)
            if atelier:
                self.desk.maximize(FOLIO)
            if getattr(args, "url", None):
                self.apps[LUMEN].open(args.url)
                self.show(LUMEN)
            if getattr(args, "cartograph", False) or getattr(args, "constellation", False):
                self.show(CARTOGRAPH)
            if getattr(args, "observatory", False) or getattr(args, "constellation", False):
                self.show(OBSERVATORY)
            if getattr(args, "keystone", False):
                self.show(KEYSTONE)
            if getattr(args, "loupe", False):
                self.show(LOUPE)
            if getattr(args, "constellation", False):
                self.tile_constellation()
            if getattr(args, "review", None) is not None:
                from atelier_review import Review
                from glass_review import Inspector
                draft = stack.enter_context(Review(self.wallet, args.review))
                self.inspector = Inspector(draft)
                self.desk.focus(FOLIO)
                if not self.desk.windows[FOLIO].zoom:
                    self.desk.maximize(FOLIO)
                self.attention()
            self.apps[CONDUIT].start()
            self._stack = stack.pop_all()

    def facts(self):
        return {"desktop": "VesperGlass Constellation (Vello, hosted)", "ide": "Atelier / Folio", **self.connections}

    def tile_constellation(self):
        visible = self.desk.visible()
        if not visible:
            return
        rects = mason_tile_rects(self.desk.arena, len(visible))
        for owner, rect in zip(visible, rects):
            self.desk.windows[owner].zoom = False
            self.desk.place(owner, rect)
        self.hint(f"Tiled {len(visible)} windows with MasonTile")

    def transclude_plot(self):
        card = self.apps[CONDUIT].transclusion_card()
        self.apps[FOLIO].attach_transclusion(card)
        self.show(FOLIO)
        self.hint(f"Transcluded {card.title} into Folio")

    def _run_palette_action(self, item):
        if item is None:
            return
        if item.action.startswith("open:"):
            self.show(int(item.action.split(":", 1)[1]))
        elif item.action == "tile":
            self.tile_constellation()
        elif item.action == "overview":
            self.overview = not self.overview
        elif item.action == "transclude":
            self.transclude_plot()
        elif item.action == "tray":
            if self.tray.selected:
                self.inspecting_pill = True
            else:
                self.hint("Semisolate tray is empty")
        self.changed()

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
        if owner in (CARTOGRAPH, OBSERVATORY, KEYSTONE, LOUPE):
            w = min(a.w, 920)
            h = min(a.h, 640)
            shift = (owner - CARTOGRAPH) * 24
            return Rect(cx - w // 2 + shift, cy - h // 2 + shift, w, h)
        w, h = min(a.w, 1060), min(a.h, 760)
        return Rect(cx-w//2, cy-h//2, w, h)

    def show(self, owner):
        if owner not in self.apps:
            raise KeyError("unknown application")
        if owner == LUMEN:
            self.apps[LUMEN].open()
            self.connections["browser"] = "Lumen (origin capsules, Vello)"
        if owner in self.desk.windows:
            self.desk.focus(owner)
        else:
            self.desk.open(owner, self._initial(owner))
        self.changed(owner)

    def changed(self, owner=None):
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
        self.desk.resize(width, height)
        self._background = None
        self._cache.clear()
        self.drag = None
        self.changed()

    def tick(self):
        for k, app in self.apps.items():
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
        if self.desk.seat.xray:
            self.apps[LUMEN].browser.dismiss()
            if self.inspector:
                self.inspector.review.close()
                self.inspector = None
        self.visible_review = None
        self.drag = None
        self.status = ""
        self.desk.transfer(Gesture.ATTENTION, self.apps)
        self.changed()

    def review(self):
        d = self.desk
        if d.seat.xray and d.front == FOLIO and self.inspector:
            return d.seat.focus, self.inspector.layout(d.width, d.height), d.width, d.height
        if d.seat.xray and d.front == LUMEN:
            action = self.apps[LUMEN].browser.review
            if action:
                return d.seat.focus, action, d.width, d.height
        return None

    def presented(self, ticket):
        self.visible_review = ticket if ticket == self.review() else None
        if self.visible_review and self.inspector:
            self.inspector.presented(ticket[1])

    def _apply_edit(self, focus, page):
        from folio import Editor
        panel = self.inspector
        try:
            head = panel.approve(self.desk.seat, focus, page)
        finally:
            if not panel.review.action:
                self.inspector = None
        app = self.apps[FOLIO]
        app.editor = Editor.open(app.wallet, panel.review.files[0].name)
        app.reveal = True
        app.message = f"Applied to Oxbow generation {head}"

    def _gesture(self, gesture):
        accepted = self._app(self.desk.transfer, gesture, self.apps)
        if accepted:
            self.hint("Selection offered" if gesture in (Gesture.DRAG, Gesture.COPY) else "Selection delivered")
        elif accepted is not None:
            self.hint("Choose selected text in one window and a different destination")

    def key(self, key, *, ctrl=False, shift=False, alt=False):
        desk = self.desk
        if key == "f12":
            self.palette.toggle(False)
            self.overview = False
            self.attention()
            return
        if self.inspecting_pill and self.tray.selected:
            pill = self.tray.selected
            if key == "escape":
                _, msg = self.tray.resolve(pill.pill_id, commit=False, xray_active=desk.seat.xray)
                self.inspecting_pill = False
                self.hint(msg)
                return
            if key == "return" and ctrl and not shift:
                ok, msg = self.tray.resolve(pill.pill_id, commit=True, xray_active=desk.seat.xray)
                if ok:
                    self.inspecting_pill = False
                    if desk.seat.xray:
                        self.attention()
                self.hint(msg)
                return
        if self.palette.open:
            handled, chosen = self.palette.key(key)
            if chosen is not None:
                self._run_palette_action(chosen)
            elif handled:
                self.changed()
            return
        if self.review():
            if key == "escape":
                self.attention()
            elif self.inspector and self.inspector.step(key):
                self.visible_review = None
                self.changed()
            elif key == "return" and ctrl and not shift and self.visible_review == self.review():
                focus, action, _, _ = self.visible_review
                self.visible_review = None
                if self.inspector:
                    self._app(self._apply_edit, focus, action)
                else:
                    self._app(self.apps[LUMEN].browser.approve, desk.seat, focus, action)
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
                self.inspecting_pill = False
                self.attention()
            return
        if ctrl and shift and key == "k":
            self.palette.toggle()
            self.changed()
            return
        if ctrl and key == "k" and not (desk.front == FOLIO and self.apps[FOLIO].studio and self.apps[FOLIO].studio.enabled):
            self.palette.toggle()
            self.changed()
            return
        if ctrl and shift and key == "o":
            self.overview = not self.overview
            self.changed()
            return
        if ctrl and shift and key == "m":
            self.tile_constellation()
            return
        if ctrl and shift and key == "p":
            self.transclude_plot()
            return
        if ctrl and shift and key == "f":
            if self.tray.selected:
                self.inspecting_pill = not self.inspecting_pill
            else:
                self.hint("Semisolate tray is empty")
            self.changed()
            return
        if self.overview and key == "escape":
            self.overview = False
            self.changed()
            return
        if alt and desk.front == LUMEN and key in ("left", "right"):
            self._app(self.apps[LUMEN].browser.history_step, -1 if key == "left" else 1)
            return
        if ctrl and key in ("1", "2", "3"):
            desk.switch(int(key)-1, move=shift)
            self.changed()
            return
        if ctrl and key == "q":
            self.request_quit()
            return
        if key == "f1":
            self.hint("Ctrl+K  Palette   Ctrl+Shift+M  Tile   Ctrl+Shift+O  Overview   F12  X-Ray")
            return
        if desk.front:
            if key == "f11":
                desk.maximize(desk.front)
                self.changed()
            else:
                self._app(self.apps[desk.front].key, key, ctrl, shift)

    def text(self, text):
        self.desk.seat.advance()
        if self.palette.open:
            if self.palette.insert(text):
                self.changed()
            return
        if self.desk.front and not self.desk.seat.xray:
            self._app(self.apps[self.desk.front].insert, text)

    def scroll(self, x, y, amount):
        self.desk.seat.advance()
        if not self.desk.seat.xray:
            hit = self.desk.layout((x, y)).hit
            if hit is not None:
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
        for k in reversed(self.desk.visible()):
            r = self.desk.bounds(k)
            if r.has(*self.mouse):
                return next(((k, name) for name, b in ui.controls(r) if b.has(*self.mouse)), None)
        return None

    def _down(self, x, y, ctrl, shift, twice):
        d = self.desk
        if self.review():
            return
        if ui.shield(d.width).has(x, y):
            self.attention()
            return
        if not d.seat.xray:
            if d.width >= 980 and ui.palette_button(d.width).has(x, y):
                self.palette.toggle()
                return
            if d.width >= 1120 and ui.tray_button(d.width).has(x, y):
                if self.tray.selected:
                    self.inspecting_pill = not self.inspecting_pill
                else:
                    self.hint("Semisolate tray is empty")
                return
            for i, b in enumerate(ui.spaces(d.width)):
                if b.has(x, y):
                    d.switch(i, move=shift)
                    return
            for owner, r in ui.dock_items(d, self.apps):
                if r.has(x, y):
                    self.overview = False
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
        k = hit.owner
        d.focus(k)
        r = d.bounds(k)
        if d.seat.xray:
            if self.apps[k].has_selection() and not d.seat.offer:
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
            self._app(self.apps[k].pointer, "down", x, y, ctrl=ctrl, shift=shift)

    def pointer(self, phase, x, y, *, ctrl=False, shift=False, twice=False):
        d = self.desk
        old = self._hover()
        x, y = max(0, min(d.width-1, x)), max(0, min(d.height-1, y))
        self.mouse = x, y
        if phase == "down":
            self.drag = None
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
        frame = Scene(d.width, d.height, ui.INK)
        if self._background is None:
            self._background = Scene(d.width, d.height)
            ui.wallpaper(self._background)
        frame.extend(self._background)
        layout = d.layout()
        # The hosted sink has one primary plane. Never advertise display
        # overlays merely because a window happens to be aligned.
        plan = self.picker.plan(layout, xray=d.seat.xray)
        hover = self._hover()
        views = []
        for p in plan.primary:
            k = p.owner
            app = self.apps[k]
            stamp = (self.epoch.get(k, 0), app.version(), d.front == k, d.seat.xray,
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
                          mouse=self.mouse if hover and hover[0] == k else None, clock=cursor)
            frame.extend(layer)
            cache[k] = layer
        self._cache = cache
        if not cache:
            size = min(288, d.height//2)
            emblem(frame, (d.width-size)//2, (d.height-size)//2-22, size, ui.INK)
        now = now or datetime.now().astimezone()
        self._minute = now.minute
        ui.bar(frame, d, self.apps, now, tray=self.tray, frame_ms=self.frame_ms)
        if self.overview:
            ui.overview_grid(frame, d, self.apps)
        ui.dock(frame, d, self.apps, self.mouse)
        if self.inspecting_pill and self.tray.selected:
            ui.feedforward_panel(frame, self.tray.selected, xray=d.seat.xray)
        if self.palette.open:
            ui.omni_palette(frame, self.palette)
        if d.seat.xray:
            message = "X-Ray   Ctrl+Shift+C  Copy    Ctrl+Shift+V  Paste    Esc  Return"
            ui.hint(frame, self.status or message, trusted=True)
        elif self.status:
            ui.hint(frame, self.status)
        self.review_frame = self.review()
        paint = self.inspector.paint if self.inspector else ui.review
        if self.review_frame and not paint(frame, self.review_frame[1]):
            self.review_frame = None
        self.pending = False
        return frame

    def close(self):
        self._stack.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class Presenter:
    def __init__(self):
        self.device = Renderer()
        self.plane = self.clock = None

    def present(self, desktop, scanout, *, now=None, cursor=True):
        scene = desktop.scene(now=now, cursor=cursor)
        ticket = desktop.review_frame
        receipt = self.render(scene, desktop.desk.front, desktop.damage, scanout)
        if receipt is not None:
            desktop.presented(ticket)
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
            self.plane = Plane(*size)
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

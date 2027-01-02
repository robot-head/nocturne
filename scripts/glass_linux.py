"""VesperGlass host for one explicitly granted Linux xdg_toplevel."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
import struct
import subprocess
from threading import Condition
from time import monotonic

from astral_store import Store
from crucible_linux import Devbox
from glass_art import circle, icon
import glass_chrome as ui
from glass_manager import Rect
from wayland_bridge import Surface, frame_limit


@dataclass(frozen=True, eq=False)
class Presentation:
    number: int
    surface: Surface


class Port:
    """The display worker owns one frame until a matching scanout."""
    def __init__(self):
        self.condition = Condition()
        self.deadline = monotonic()+300
        self.closing = None
        self.pending = None
        self.number = 0

    def checkpoint(self):
        if self.closing is not None and monotonic() >= self.closing:
            raise InterruptedError("Linux window closed")
        if monotonic() >= self.deadline:
            raise TimeoutError("Linux window timed out")

    def stop(self):
        with self.condition:
            if self.closing is None:
                self.closing = monotonic()+1
            self.condition.notify_all()

    def present(self, surface):
        with self.condition:
            self.number += 1
            self.pending = Presentation(self.number, surface)
            self.condition.notify_all()
            try:
                if not self.condition.wait_for(
                        lambda: self.pending is None or self.closing is not None,
                        max(0, self.deadline-monotonic())):
                    raise TimeoutError("Linux presentation timed out")
                return self.closing is None
            finally:
                self.pending = None

    def release(self, ticket):
        with self.condition:
            if ticket is self.pending and ticket is not None:
                self.pending = None
                self.condition.notify_all()


class LinuxWindow:
    label, domain, icon = "Linux devbox", "@nocturne/aegis", "linux"
    provenance = trusted_edge = accent = "f4ac51"
    accept_drop = False

    def __init__(self, spec, args=(), *, capture=None, interactive=False):
        if capture is not None and interactive:
            raise ValueError("input requires a live Linux window")
        project, store, kernel, entry = spec
        self.project, self.store, self.kernel = map(Path, (project, store, kernel))
        self.argv = [entry, *args]
        self.capture = capture
        self.interactive = interactive
        self.seat = self.paper = None
        self.shown = self.inside = False
        self.reviewing = False
        self.pending_paste = None
        self.rev = 0
        self.frame = self.packet = self.future = self.port = None
        self.paused = self.step = self.original = False
        self.state, self.arch, self.root = "Starting", "", ""
        self.buttons = {}
        self.worker = ThreadPoolExecutor(1, thread_name_prefix="wayland")

    def _run(self, port):
        with Store(self.store) as store:
            box = Devbox.open(store, self.project, self.kernel, wayland=True)
            self.arch = box.image.arch
            self.root = box.image.root.hex()[:12]
            accept = (frame_limit(self.capture, wayland=True, stage2=False)
                      if self.capture is not None else port.present)
            return box.execute(self.argv, checkpoint=port.checkpoint, on_frame=accept, seat=self.seat)

    def open(self):
        if self.future is not None:
            return
        self.port = Port()
        if self.interactive:
            from wayland_seat import Seat
            self.seat = Seat()
        self.shown = self.inside = False
        self.paper = None
        self.state, self.arch, self.root = "Starting", "", ""
        self.frame = self.packet = None
        self.paused = self.step = False
        self.rev += 1
        self.future = self.worker.submit(self._run, self.port)
        if self.capture is not None:
            self.poll(wait=True)

    def stop(self):
        self.pending_paste = None
        self.reviewing = False
        if self.seat:
            self.seat.focus(False)
            self.seat.stop()
        if self.port is not None:
            self.port.stop()

    def close(self):
        self.stop()
        self.worker.shutdown(wait=True, cancel_futures=True)

    def _show(self, frame):
        self.frame = frame
        view = frame.surface
        self.packet = struct.pack("<4sIIHH", b"NDF1", view.width, view.height, 1, 0)+view.rgba

    def poll(self, *, wait=False):
        if self.future is None:
            return False
        if wait or self.future.done():
            future, self.future = self.future, None
            self.rev += 1
            self.paused = self.step = False
            try:
                result = future.result()
                if result.status:
                    raise ValueError(f"Linux process exited with status {result.status}")
                if self.capture is not None:
                    self._show(Presentation(self.capture, result.surface))
                self.state = "Captured" if self.capture else "Closed"
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as err:
                if wait:
                    raise
                self.state = "Closed" if self.port.closing else "Stopped"
                if isinstance(err, ValueError) and self.port.closing is None:
                    self.state = str(err)[:60]
            return True
        with self.port.condition:
            new = self.port.pending
        if new is None or self.frame is new:
            return False
        self._show(new)
        self.state = "Live"
        self.rev += 1
        return True

    @property
    def active(self):
        return self.future is not None and self.port.closing is None

    def ticket(self):
        if self.active and (not self.paused or self.step):
            with self.port.condition:
                if self.port.pending is self.frame:
                    return self.frame

    def presented(self, ticket):
        if ticket is not None and ticket is self.ticket():
            self.shown = True
            self.port.release(ticket)
            self.step = False

    @property
    def note(self):
        mode = "Input on" if self.interactive else "Wayland"
        return f"{self.arch}  /  {mode}" if self.arch else mode

    def badge(self):
        return f"Linux   {self.arch}   {self.root}"

    def offer_label(self):
        if self.interactive:
            return "Focused input   ·   Ctrl+Shift+V offers selected text once"
        return "Display only   ·   No clipboard, network or GPU"

    def paste(self, document):
        if not self.reviewing or not self.active or self.paused:
            raise PermissionError("A live, focused Linux input window is required")
        payload = document.text.encode("utf-8")
        if not 1 <= len(payload) <= 4096 or b"\0" in payload:
            raise ValueError("Linux paste needs 1 to 4096 UTF-8 bytes without NUL")
        self.pending_paste = payload
        return "Text approved. Esc to offer it to Linux, or switch windows to cancel."

    def focus(self, active, *, xray=False):
        if self.seat:
            grant = active and self.shown and self.active and not self.paused
            self.reviewing = grant and xray
            if not grant or xray:
                self.inside = False
            self.seat.focus(grant and not xray)
            if self.pending_paste is not None and not self.reviewing:
                if grant:
                    self.seat.paste(self.pending_paste)
                self.pending_paste = None

    def version(self):
        return self.rev

    def has_selection(self):
        return False

    def insert(self, text):
        pass

    def key(self, key, ctrl=False, shift=False):
        if self.seat and self.active:
            if ctrl and key in (" ", "space", "right"):
                self._control(key)
            else:
                self.seat.key(key, ctrl, shift)
            return
        if ctrl or shift:
            return
        self._control(key)

    def _control(self, key):
        if key in (" ", "space") and self.active:
            self.paused, self.step = not self.paused, False
        elif key == "right" and self.paused:
            self.step = True
        elif key in ("0", "1"):
            self.original = key == "1"
        elif key == "return" and self.future is None:
            self.open()
        else:
            return
        self.rev += 1

    def scroll(self, amount):
        if self.seat:
            if self.inside:
                self.seat.scroll(amount)
        elif amount:
            self.key("1" if amount > 0 else "0")

    def pointer(self, phase, x, y, **_):
        if self.seat and self.paper and self.frame:
            r = self.paper
            if r.has(x, y):
                view = self.frame.surface
                self.seat.motion((x-r.x)*view.width//r.w, (y-r.y)*view.height//r.h)
                self.inside = True
                if phase in ("down", "up"):
                    self.seat.button(phase == "down")
                return
            if self.inside:
                self.seat.leave()
                self.inside = False
        if phase == "down":
            for key, box in self.buttons.items():
                if box.has(x, y):
                    self._control(key)
                    return

    def paint(self, scene, r, focus, clock):
        self.buttons.clear()
        x, y, w, h = r.x, r.y, r.w, r.h
        scene.rect(x, y, w, h, "0d1520")
        bar = y+h-40
        if self.frame:
            view = self.frame.surface
            scale = min((w-32)/view.width, (h-72)/view.height)
            if self.original:
                scale = min(scale, 1)
            tw, th = max(1, round(view.width*scale)), max(1, round(view.height*scale))
            left, top = x+(w-tw)//2, y+(h-40-th)//2
            self.paper = Rect(left, top, tw, th)
            scene.rect(left-1, top-1, tw+2, th+2, ui.RULE)
            scene.image(left, top, self.packet, width=tw, height=th)
        else:
            icon(scene, self.icon, x+w//2-16, y+(h-40)//2-32, 32, self.accent)
            with scene.clip(x+12, y, w-24, h-40):
                msg = "Starting Linux" if self.active else self.state
                ui.label(scene, max(x+14, x+(w-7*len(msg))//2), y+(h-40)//2+26, msg, ui.MUTED)
        scene.rect(x, bar, w, 40, ui.BAR)
        scene.rect(x, bar, w, 1, ui.RULE)
        end = x+w-12
        if self.frame:
            end -= 48
            scale_key = "0" if self.original else "1"
            scale_label = "Fit" if self.original else "1:1"
            self.buttons[scale_key] = Rect(end, bar+6, 48, 28)
            scene.rect(end, bar+6, 48, 28, "243547", 7)
            ui.mono(scene, end+13, bar+24, scale_label, ui.TEXT, 12)
            if self.active:
                end -= 36
                self.buttons["space"] = Rect(end, bar+6, 30, 28)
                if self.paused:
                    icon(scene, "play", end+6, bar+11, 18, ui.TEXT)
                else:
                    for dx in (10, 17):
                        scene.rect(end+dx, bar+14, 3, 12, ui.TEXT, 1)
            if w > 386:
                dims = f"{view.width} × {view.height}"
                end -= len(dims)*8+16
                ui.mono(scene, end, bar+24, dims, ui.MUTED, 12)
        status = "Paused" if self.paused else self.state
        tint = ui.GREEN if status == "Live" else self.accent
        circle(scene, x+17, bar+20, 4, tint)
        with scene.clip(x+28, bar, max(1, end-x-34), 39):
            ui.label(scene, x+29, bar+25, status, ui.TEXT, 13, 1)
            if self.frame and len(status) < 10:
                ui.mono(scene, x+38+8*len(status), bar+24, f"Frame {self.frame.number}", ui.MUTED, 12)

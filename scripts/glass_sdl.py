"""Host window and physical input boundary. No SDL handles are granted to clients."""
import ctypes as c
from ctypes.util import find_library
from pathlib import Path
from struct import unpack_from
import sys

from glass_pump import Pump

U32, I32, P = c.c_uint32, c.c_int32, c.c_void_p
RGBA32 = 0x16762004 if sys.byteorder == "little" else 0x16462004
KEYS = {40: "return", 41: "escape", 42: "backspace", 43: "tab", 58: "f1", 59: "f2", 65: "f8",
        68: "f11", 69: "f12", 74: "home", 75: "pageup", 76: "delete", 77: "end",
        78: "pagedown", 79: "right", 80: "left", 81: "down", 82: "up", 88: "return"}


def _load_sdl2():
    for candidate in (
        find_library("SDL2-2.0"),
        find_library("SDL2"),
        "/opt/homebrew/lib/libSDL2.dylib",
        "/usr/local/lib/libSDL2.dylib",
        "libSDL2-2.0.so.0",
    ):
        if candidate and (not candidate.startswith("/") or Path(candidate).exists()):
            try:
                return c.CDLL(candidate)
            except OSError:
                continue
    return c.CDLL("libSDL2-2.0.so.0")


class Host:
    def __init__(self, width, height):
        self.window = self.renderer = self.texture = None
        self.frame = None
        self.mouse = 0, 0
        self.keys = 0
        self.lib = _load_sdl2()
        signatures = {
            "Init": (I32, U32), "Quit": (None,), "GetError": (c.c_char_p,),
            "CreateWindow": (P, c.c_char_p, I32, I32, I32, I32, U32),
            "SetWindowMinimumSize": (None, P, I32, I32), "SetWindowMaximumSize": (None, P, I32, I32),
            "GetDisplayUsableBounds": (I32, I32, P), "DestroyWindow": (None, P),
            "CreateRenderer": (P, P, I32, U32), "DestroyRenderer": (None, P),
            "CreateTexture": (P, P, U32, I32, I32, I32), "DestroyTexture": (None, P),
            "UpdateTexture": (I32, P, P, c.c_char_p, I32),
            "RenderClear": (I32, P), "RenderCopy": (I32, P, P, P, P),
            "RenderPresent": (None, P), "PollEvent": (I32, P),
            "WaitEventTimeout": (I32, P, I32), "GetModState": (I32,),
            "StartTextInput": (None,), "StopTextInput": (None,),
        }
        for name, (result, *parameters) in signatures.items():
            func = getattr(self.lib, "SDL_"+name)
            func.restype, func.argtypes = result, parameters
            setattr(self, name, func)
        self._check(self.Init(0x20))
        try:
            area = (I32*4)()
            if self.GetDisplayUsableBounds(0, area) == 0:
                width = max(640, min(width, area[2]-32))
                height = max(440, min(height, area[3]-64))
            self.size = width, height
            self.window = self._handle(self.CreateWindow(b"Nocturne  /  VesperGlass", 0x2fff0000,
                                                         0x2fff0000, width, height, 0x24))
            self.SetWindowMinimumSize(self.window, 640, 440)
            self.SetWindowMaximumSize(self.window, 4096, 4096)
            self.renderer = self._handle(self.CreateRenderer(self.window, -1, 0))
            self.StartTextInput()
        except BaseException:
            self.close()
            raise

    def _check(self, result):
        if result < 0:
            raise OSError(self.GetError().decode(errors="replace"))

    def _handle(self, value):
        if not value:
            self._check(-1)
        return value

    def latch(self, width, height, data):
        if len(data) != 4*width*height:
            raise ValueError("scanout size mismatch")
        if self.frame != (width, height):
            replacement = self._handle(self.CreateTexture(self.renderer, RGBA32, 1, width, height))
            if self.texture:
                self.DestroyTexture(self.texture)
            self.texture, self.frame = replacement, (width, height)
        self._check(self.UpdateTexture(self.texture, None, bytes(data), width*4))
        self.repaint()

    def repaint(self):
        if self.texture:
            self._check(self.RenderClear(self.renderer))
            self._check(self.RenderCopy(self.renderer, self.texture, None, None))
            self.RenderPresent(self.renderer)

    def dispatch(self, d, raw):
        kind, = unpack_from("<I", raw)
        if kind == 0x100:
            d.request_quit()
        elif kind == 0x200:
            event = raw[12]
            if event in (5, 6):
                width, height = unpack_from("<ii", raw, 16)
                if 640 <= width <= 4096 and 440 <= height <= 4096 and (width, height) != self.size:
                    self.size = width, height
                    d.resize(width, height)
            elif event == 3:
                self.repaint()
            elif event == 12:
                d.host_active = True
                d.sync_linux()
            elif event == 13:
                d.host_active = False
                d.sync_linux()
                self.keys = 0
                d.drag = None
                if d.shell.panel:
                    d.shell.close()
                    d.changed()
                if d.desk.seat.xray:
                    d.attention()
            # SDL emits one SDL_QUIT for the last window. Treating the
            # paired close notification as a second confirmation could
            # otherwise discard a modified buffer on a single click.
        elif kind in (0x300, 0x301):
            scan, symbol, mods = unpack_from("<iiH", raw, 16)
            self.keys = mods
            key = KEYS.get(scan, chr(symbol).lower() if 32 <= symbol <= 126 else None)
            if (kind == 0x300 and key is not None and
                    not (raw[13] and (scan in (58, 68, 69) or (mods & 0xfc0 and key != "backspace")))):
                d.key(key, ctrl=bool(mods & 0xc0), shift=bool(mods & 3),
                      alt=bool(mods & 0x300), meta=bool(mods & 0xc00))
        elif kind == 0x303 and not self.keys & 0xfc0:
            d.text(bytes(raw[12:44]).split(b"\0", 1)[0].decode("utf-8", "replace"))
        elif kind in (0x400, 0x401, 0x402):
            if kind != 0x400 and raw[16] != 1:
                return
            self.mouse = unpack_from("<ii", raw, 20)
            mods = self.GetModState()
            d.pointer(("move", "down", "up")[kind-0x400], *self.mouse,
                      ctrl=bool(mods & 0xc0), shift=bool(mods & 3), twice=raw[18] == 2)
        elif kind == 0x403:
            amount, flipped = unpack_from("<iI", raw, 20)
            x, y = self.mouse
            d.scroll(max(0, x), max(0, y), max(-100, min(100, amount * (3 if flipped else -3))))

    def run(self, desktop, *, presenter=None):
        event = (c.c_ubyte*64)()
        with Pump(presenter) as pump:
            while not desktop.quit:
                pump.poll(desktop, self.latch)
                if desktop.tick():
                    pump.submit(desktop)
                timeout = 4 if pump.flight else 8 if desktop.animating else 20 if desktop.console.busy else 160
                if self.WaitEventTimeout(event, timeout):
                    self.dispatch(desktop, event)
                    # A high-rate pointer must not starve scanout.
                    for _ in range(127):
                        if desktop.quit or not self.PollEvent(event):
                            break
                        self.dispatch(desktop, event)

    def close(self):
        self.StopTextInput()
        if self.texture:
            self.DestroyTexture(self.texture)
        if self.renderer:
            self.DestroyRenderer(self.renderer)
        if self.window:
            self.DestroyWindow(self.window)
        self.texture = self.renderer = self.window = None
        self.Quit()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

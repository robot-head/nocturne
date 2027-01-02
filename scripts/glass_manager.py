"""Hosted workspace manager. The seat and compositor own all focus and transfer state."""
from dataclasses import dataclass
from functools import lru_cache
from struct import Struct

import local_library
from glass_input import Focus, Gesture, NONE
from glass_layout import Layer, compose
from workspace_doc import Document

TOP = 28
BOTTOM = 88
GAP = 12
HEADER = 44
SPACES = 9
LINUX = 9
BOX = Struct("<4H")


@dataclass(frozen=True, slots=True)
class Rect:
    x: int
    y: int
    w: int
    h: int

    def has(self, x, y):
        return self.x <= x < self.x+self.w and self.y <= y < self.y+self.h


@lru_cache(maxsize=1)
def mason():
    return local_library.load("vesperglass/shell", "mason", {
        "tile": ("u64", "u64", "word_buffer"), "reshape": ("u64",)*5,
        "neighbor": ("words", "u64", "u64")}, ("vesperglass",))


@lru_cache(maxsize=64)
def tiles(arena, count):
    if not 0 < count <= 32:
        return ()
    result = bytearray(count*BOX.size)
    if mason().call("tile", arena.w, arena.h, result) != count:
        return ()
    return tuple(Rect(arena.x+x, arena.y+y, w, h) for x, y, w, h in BOX.iter_unpack(result))


@dataclass(slots=True)
class Surface:
    identity: Focus
    bounds: Rect
    space: int
    zoom: bool = False
    hidden: bool = False
    lens: object = None


class Manager:
    def __init__(self, seat, width, height, *, tiled=False):
        self.seat = seat
        self.windows = {}
        self.shares = {}
        self.children = {}
        self.serial = 0
        self.space = 0
        self.order = []
        self.tiling = [tiled]*SPACES
        self.resize(width, height)

    @property
    def front(self):
        return self.seat.focus.owner

    @property
    def arena(self):
        return Rect(GAP, TOP+GAP, self.width-2*GAP, self.height-TOP-BOTTOM-GAP)

    def resize(self, width, height):
        if (type(width) is not int or type(height) is not int
                or not (640 <= width <= 4096 and 440 <= height <= 4096)):
            raise ValueError("desktop requires 640×440 through 4096×4096")
        self.width, self.height = width, height
        for item in self.windows.values():
            item.bounds = self.fit(item.bounds)

    def fit(self, requested):
        if any(type(v) is not int for v in (requested.x, requested.y, requested.w, requested.h)):
            raise TypeError("expected integer surface coordinates")
        a = self.arena
        w = min(a.w, max(320, requested.w))
        h = min(a.h, max(200, requested.h))
        x = max(a.x, min(requested.x, a.x+a.w-w))
        y = max(a.y, min(requested.y, a.y+a.h-h))
        return Rect(x, y, w, h)

    def bounds(self, owner):
        item = self.windows[owner]
        if item.zoom:
            return self.arena
        if self.tiling[item.space] and not item.hidden:
            keys = self.panes(item.space)
            layout = tiles(self.arena, len(keys))
            return layout[keys.index(owner)] if layout else self.arena
        return item.bounds

    def panes(self, space):
        return sorted(k for k, item in self.windows.items() if item.space == space and not item.hidden)

    def paintable(self):
        keys = self.visible()
        if self.tiling[self.space] and keys and (self.windows[keys[-1]].zoom
                                                or not tiles(self.arena, len(keys))):
            return keys[-1:]
        return keys

    def set_tiling(self, enabled):
        if self.tiling[self.space] and not enabled:
            for key in self.visible():
                self.windows[key].bounds = self.bounds(key)
        self.tiling[self.space] = enabled
        for key in self.visible():
            self.windows[key].zoom = False

    def navigate(self, key):
        keys = self.panes(self.space)
        if self.front not in keys or len(keys) < 2 or key not in ("h", "j", "k", "l"):
            return
        source = keys.index(self.front)
        if self.tiling[self.space] and not tiles(self.arena, len(keys)):
            target = (source+(-1 if key in ("h", "k") else 1)) % len(keys)
        else:
            rects = [self.bounds(owner) for owner in keys]
            raw = b"".join(BOX.pack(b.x, b.y, b.w, b.h) for b in rects)
            target = mason().call("neighbor", raw, source, "hjkl".index(key))-1
            if target < 0:
                return
        self.focus(keys[target])

    def visible(self):
        return [key for key in self.order
                if self.windows[key].space == self.space and not self.windows[key].hidden]

    def layout(self, pointer=None):
        layers = []
        children = {}
        self.shares = {k: view for k, view in self.shares.items() if view.live(self.windows)}
        for i, key in enumerate(self.paintable(), 1):
            a = self.bounds(key)
            lens = self.windows[key].lens
            parent = len(layers)
            layers.append(Layer(key, i, a.x, a.y, a.w, a.h, lens=lens.wire if lens else None))
            share = self.shares.get(key)
            if share and not self.seat.xray and (b := share.location(a)):
                children[len(layers)] = share
                layers.append(Layer(share.source.owner, 1, b.x, b.y, b.w, b.h, host=key, parent=parent))
        result = compose(self.width, self.height, layers, pointer=pointer)
        self.children = {p.index: (children[p.index], Rect(p.x, p.y, p.width, p.height))
                         for p in result.paint if p.depth == 2}
        return result

    def _select(self, target):
        self.seat.select(target.identity)
        if self.tiling[self.space]:
            for owner in self.visible():
                if self.windows[owner] is not target:
                    self.windows[owner].zoom = False

    def open(self, owner, bounds):
        if (type(owner) is not int or not 2 <= owner < 1 << 64 or owner in self.windows
                or len(self.windows) >= 32):
            raise ValueError("invalid or duplicate client")
        surface = Surface(Focus(owner, self.serial+1), self.fit(bounds), self.space)
        self._select(surface)
        self.serial += 1
        self.windows[owner] = surface
        self.order.append(owner)

    def focus(self, owner):
        target = self.windows[owner]
        if target.space != self.space:
            self.switch(target.space)
        self._select(target)
        target.hidden = False
        self.order.remove(owner)
        self.order.append(owner)

    def _activate(self):
        keys = self.visible()
        if keys:
            self.seat.select(self.windows[keys[-1]].identity)
        elif self.seat.focus != NONE:
            self.seat.revoke(self.seat.focus)

    def hide(self, owner, *, close=False):
        item = self.windows[owner]
        self.seat.revoke(item.identity)
        item.hidden = True
        if close:
            self.windows.pop(owner)
            self.order.remove(owner)
            self.shares = {k: view for k, view in self.shares.items()
                           if k != owner and view.source.owner != owner}
        self._activate()

    def maximize(self, owner):
        self.focus(owner)
        item = self.windows[owner]
        item.zoom = not item.zoom

    def place(self, owner, bounds):
        item = self.windows[owner]
        if not item.zoom:
            fitted = self.fit(bounds)
            if self.tiling[self.space] and fitted != self.bounds(owner):
                self.set_tiling(False)
            item.bounds = fitted

    def next(self):
        keys = self.visible()
        if len(keys) >= 2:
            self.focus(keys[-2])

    def switch(self, space, *, move=False):
        if type(space) is not int or not 0 <= space < SPACES:
            raise ValueError("unknown workspace")
        if space == self.space:
            return
        active = self.front
        if self.seat.xray:
            self.seat.physical(Gesture.CANCEL)
        if active:
            self.seat.revoke(self.windows[active].identity)
            if move:
                self.windows[active].space = space
        self.space = space
        if move and active:
            self.focus(active)
        else:
            self._activate()

    def transfer(self, gesture, apps):
        """Resolve the clipboard at redemption. Never expose it to another app before that."""
        if gesture in (Gesture.ATTENTION, Gesture.CANCEL):
            self.seat.physical(gesture)
            return False
        if self.front not in apps or not self.seat.xray:
            return False
        if gesture in (Gesture.COPY, Gesture.DRAG):
            source = apps[self.front]
            plot = gesture == Gesture.DRAG and getattr(source, "offers_plot", lambda: False)()
            self.seat.physical(gesture, revision=source.version() if plot or source.has_selection() else 0)
            return bool(self.seat.offer)
        if gesture not in (Gesture.PASTE, Gesture.DROP):
            raise ValueError("unrecognized user intent")
        offer = self.seat.offer
        source = apps.get(offer.source.owner) if offer else None
        current = source.version() if source else 0
        grant = self.seat.physical(gesture, current=current)
        if grant is None or self.windows[grant.source.owner].identity != grant.source:
            return False
        if self.seat.focus != self.windows[self.front].identity:
            return False
        if grant.drag and not getattr(apps[self.front], "accept_drop", True):
            raise PermissionError("Use Ctrl+Shift+V to grant text to this window")
        if grant.drag and getattr(source, "offers_plot", lambda: False)():
            from glass_share import PlotHolder
            self.shares[self.front] = PlotHolder(grant.source, self.seat.focus, source, apps[self.front])
            return "Live plot attached. Esc to leave X-Ray."
        if grant.drag and hasattr(source, "directory"):
            # Only a redeemed physical drag may carry a child directory.
            # Copy/paste stays text-only, even from a selected folder.
            child = source.directory(grant.revision)
            if child is not None:
                receive = getattr(apps[self.front], "accept_directory", None)
                if receive is None:
                    raise PermissionError("This app cannot accept directory grants")
                return receive(child)
        receive = getattr(apps[self.front], "paste", None)
        if receive is None:
            raise PermissionError("This app cannot accept text")
        text = source.selection(grant.revision)
        if not text or source.version() != grant.revision:
            return False
        # Transfer a fresh document. Its causal past must not disclose
        # deleted text or a command the user did not select.
        packet = Document(text).export()
        return receive(Document.restore(packet))

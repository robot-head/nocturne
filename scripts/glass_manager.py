"""Hosted workspace manager. The seat and compositor own all focus and transfer state."""
from dataclasses import dataclass

from glass_input import Focus, Gesture, NONE
from glass_layout import Layer, compose
from workspace_doc import Document

TOP = 44
BOTTOM = 88
GAP = 12
HEADER = 44
SPACES = 3


@dataclass(frozen=True, slots=True)
class Rect:
    x: int
    y: int
    w: int
    h: int

    def has(self, x, y):
        return self.x <= x < self.x+self.w and self.y <= y < self.y+self.h


@dataclass(slots=True)
class Surface:
    identity: Focus
    bounds: Rect
    space: int
    zoom: bool = False
    hidden: bool = False


class Manager:
    def __init__(self, seat, width, height):
        self.seat = seat
        self.windows = {}
        self.serial = 0
        self.space = 0
        self.order = []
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
        return self.arena if item.zoom else item.bounds

    def visible(self):
        return [key for key in self.order
                if self.windows[key].space == self.space and not self.windows[key].hidden]

    def layout(self, pointer=None):
        layers = []
        for i, key in enumerate(self.visible(), 1):
            a = self.bounds(key)
            layers.append(Layer(key, i, a.x, a.y, a.w, a.h))
        return compose(self.width, self.height, layers, pointer=pointer)

    def open(self, owner, bounds):
        if (type(owner) is not int or not 2 <= owner < 1 << 64 or owner in self.windows
                or len(self.windows) >= 32):
            raise ValueError("invalid or duplicate client")
        surface = Surface(Focus(owner, self.serial+1), self.fit(bounds), self.space)
        self.seat.select(surface.identity)
        self.serial += 1
        self.windows[owner] = surface
        self.order.append(owner)

    def focus(self, owner):
        target = self.windows[owner]
        if target.space != self.space:
            self.switch(target.space)
        self.seat.select(target.identity)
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
        self._activate()

    def maximize(self, owner):
        self.focus(owner)
        item = self.windows[owner]
        item.zoom = not item.zoom

    def place(self, owner, bounds):
        item = self.windows[owner]
        if not item.zoom:
            item.bounds = self.fit(bounds)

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
            self.seat.physical(gesture, revision=source.version() if source.has_selection() else 0)
            return bool(self.seat.offer)
        if gesture not in (Gesture.PASTE, Gesture.DROP):
            raise ValueError("unrecognized user intent")
        offer = self.seat.offer
        source = apps.get(offer.source.owner) if offer else None
        current = source.version() if source else 0
        grant = self.seat.physical(gesture, current=current)
        if grant is None or self.windows[grant.source.owner].identity != grant.source:
            return False
        text = source.selection(grant.revision)
        if not text or source.version() != grant.revision:
            return False
        # Transfer a fresh document. Its causal past must not disclose
        # deleted text or a command the user did not select.
        packet = Document(text).export()
        return apps[self.front].paste(Document.restore(packet))

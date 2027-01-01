"""Two-frame typed reconciliation. No history or surface handles in a View."""
from dataclasses import dataclass, replace
from enum import IntEnum
from functools import lru_cache
import struct

import local_library

VIEW = struct.Struct("<8Q")
ITEM = struct.Struct("<12Q")


class Change(IntEnum):
    REUSE = 0
    PAINT = 1
    LAYOUT = 2
    MOUNT = 3


@dataclass(frozen=True)
class View:
    owner: int
    key: int
    parent: int
    kind: int
    revision: int
    bounds: tuple[int, int, int, int]
    length: int = 0
    count: int = 0

    def fields(self):
        def valid(values, limit, size):
            if len(values) != size or any(type(v) is not int or not 0 <= v < limit for v in values):
                raise ValueError("invalid view record")
            return values

        bounds = valid(self.bounds, 65536, 4)
        geometry = sum(v << (16*i) for i, v in enumerate(bounds))
        return valid((self.owner, self.key, self.parent, self.kind, self.revision,
                      geometry, self.length, self.count), 1 << 64, 8)


@dataclass(frozen=True)
class Widget:
    view: View
    cursor: int
    first: int
    focused: bool
    change: Change


@lru_cache(maxsize=1)
def engine():
    return local_library.load("vesperglass/tree", "tree", {
        "reconcile_tree": ("words", "words", "word_buffer"),
    }, ("vesperglass/views",))


class Tree:
    def __init__(self):
        self.widgets = ()

    def state(self, owner, key, *, cursor=None, first=None, focus=False):
        old = self.widgets
        target = next((w for w in old if (w.view.owner, w.view.key) == (owner, key)), None)
        if target is None:
            raise KeyError("unmounted widget")
        cursor = target.cursor if cursor is None else cursor
        first = target.first if first is None else first
        if (type(cursor) is not int or type(first) is not int or type(focus) is not bool
                or not (0 <= cursor <= target.view.length and 0 <= first < max(1, target.view.count))):
            raise ValueError("invalid widget state")
        fresh = replace(target, cursor=cursor, first=first, focused=target.focused or focus)
        self.widgets = tuple(fresh if w is target else replace(w, focused=False) if focus else w
                             for w in old)

    def reconcile(self, views):
        if len(views) > 128:
            raise ValueError("widget quota exceeded")
        prior = b"".join(ITEM.pack(*w.view.fields(), w.cursor, w.first, w.focused, w.change)
                         for w in self.widgets)
        requests = b"".join(VIEW.pack(*v.fields()) for v in views)
        output = bytearray(ITEM.size*len(views))
        count = engine().call("reconcile_tree", prior, requests, output)
        if not count:
            raise ValueError("invalid or cross-domain view tree")
        fresh = []
        for v, row in zip(views, ITEM.iter_unpack(output), strict=True):
            if tuple(row[:8]) != v.fields():
                raise ValueError("mismatched widget identity")
            fresh.append(Widget(v, row[8], row[9], bool(row[10]), Change(row[11])))
        if sum(w.change != Change.REUSE for w in fresh) != count-1:
            raise ValueError("wrong damage count")
        removed = {(w.view.owner, w.view.key) for w in self.widgets}
        removed.difference_update((w.view.owner, w.view.key) for w in fresh)
        self.widgets = tuple(fresh)
        return count-1+len(removed)

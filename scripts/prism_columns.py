"""Borrowed Prism table views on the native Conduit AoSoA layout."""
from dataclasses import dataclass, replace
from functools import lru_cache
import re
import struct

from blake3 import blake3

import conduit
import local_library

MAX = (1 << 64)-1
OPS = {"eq": 1, "gt": 2, "ge": 3, "lt": 4}
EXPORTS = {
    "select": ("words", "u64", "u64", "u64", "u64"),
    "filter": ("words", "u64", "u64", "u64", "u64", "u64", "buffer"),
    "aggregate": ("words", "u64", "u64", "bytes", "word_buffer"),
}


@lru_cache(maxsize=1)
def engine():
    return local_library.load("prism/columns", "columns", EXPORTS)


def identifier(raw):
    return int.from_bytes(blake3(raw).digest(8), "little") or 1


@dataclass(frozen=True)
class Layout:
    names: tuple
    text: frozenset = frozenset()

    def __post_init__(self):
        names = self.names
        if (not 1 <= len(names) <= 64 or len(set(names)) != len(names) or
                not self.text.issubset(names) or
                any(not re.fullmatch("[A-Za-z_][A-Za-z_0-9]{0,62}", n) for n in names)):
            raise ValueError("invalid column declaration")

    @property
    def ids(self):
        return tuple(identifier(b"prism/column/1\x00"+name.encode()+
                                (b":text" if name in self.text else b":u64")) for name in self.names)

    @property
    def schema(self):
        return identifier(b"prism/layout/1\x00"+struct.pack(f"<{len(self.names)}Q", *self.ids))

    def projection(self, names):
        if not set(names).issubset(self.names):
            raise ValueError("unknown projection")
        return Layout(tuple(names), self.text.intersection(names))

    def capacity(self):
        n = len(self.names)
        return (conduit.MAX_BYTES-8*(1+n))//(128*n)*16


def full(rows):
    tiles, tail = divmod(rows, 16)
    return b"\xff\xff"*tiles + (((1 << tail)-1).to_bytes(2, "little") if tail else b"")


@dataclass(frozen=True, repr=False)
class Batch:
    """Indices and selection masks can change. Hot columns never move."""

    storage: Layout
    data: bytes | memoryview
    count: int
    masks: bytes
    labels: tuple
    layout: Layout

    @classmethod
    def from_rows(cls, layout, rows):
        dictionaries = {name: {} for name in layout.text}
        values = []
        for row in rows:
            if len(values) >= layout.capacity() or set(row) != set(layout.names):
                raise ValueError("row exceeds page capacity or has a different layout")
            packed = []
            for name in layout.names:
                v = row[name]
                if name in dictionaries:
                    if not isinstance(v, str):
                        raise ValueError("expected a text cell")
                    items = dictionaries[name]
                    v = items.setdefault(v, len(items))
                if type(v) is not int or not 0 <= v <= MAX:
                    raise ValueError("expected a u64 cell")
                packed.append(v)
            values.append(packed)
        labels = tuple(tuple(dictionaries.get(name, ())) for name in layout.names)
        return cls(layout, conduit.tiled(layout.ids, values), len(values), full(len(values)),
                   labels, layout)

    @classmethod
    def borrow(cls, layout, frame):
        """Use a validated numeric frame only within its DataLane lease."""
        if layout.text or frame.descriptor.schema != layout.schema:
            raise ValueError("numeric Conduit schema mismatch")
        table = conduit.Table(frame, layout.ids)
        return cls(layout, frame.data, table.rows, full(table.rows), ((),)*len(table.columns), layout)

    def project(self, names):
        return replace(self, layout=self.layout.projection(names))

    def _hot(self, name):
        if name not in self.layout.names or name in self.layout.text:
            raise ValueError("expected a visible unsigned field")
        return self.storage.names.index(name)

    def where(self, name, op, value):
        index = self._hot(name)
        masks = bytearray(self.masks)
        count = engine().call("filter", self.data, self.count, index, OPS[op], value, 1, masks)
        if count > self.count:
            raise ValueError("rejected tile filter")
        return replace(self, masks=bytes(masks))

    def summary(self, name):
        result = bytearray(16)
        index = self._hot(name)
        if not engine().call("aggregate", self.data, self.count, index, self.masks, result):
            raise ValueError("rejected aggregation")
        return struct.unpack("<QQ", result)

    def __len__(self):
        return sum(b.bit_count() for b in self.masks)

    def indices(self):
        for i, (bits,) in enumerate(struct.iter_unpack("<H", self.masks)):
            while bits:
                yield i*16+(bits & -bits).bit_length()-1
                bits &= bits-1

    def value(self, index, name):
        if not 0 <= index < self.count or name not in self.layout.names:
            raise IndexError("invalid cell")
        pos = self.storage.names.index(name)
        width = len(self.storage.names)
        offset = 1 + width + (index//16*width+pos)*16 + index%16
        word, = struct.unpack_from("<Q", self.data, offset*8)
        return self.labels[pos][word] if name in self.layout.text else word

    def row(self, index):
        return {key: self.value(index, key) for key in self.layout.names}

    def rows(self):
        return (self.row(i) for i in self.indices())

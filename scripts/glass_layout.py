"""Submit an atomic Flatland transaction and pick a target in the same scene."""
from dataclasses import dataclass
from functools import lru_cache
from struct import Struct, unpack_from

import local_library

ROW = Struct("<8Q")
LIMIT = 32
OFFSCREEN = (1 << 64)-1


@dataclass(frozen=True)
class Layer:
    owner: int
    z: int
    x: int
    y: int
    width: int
    height: int
    host: int = 1
    parent: int | None = None


@dataclass(frozen=True)
class Placement:
    index: int
    owner: int
    depth: int
    order: int
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class Transaction:
    paint: tuple[Placement, ...]
    hit: Placement | None


@lru_cache(maxsize=1)
def engine():
    return local_library.load("vesperglass/layout", "layout", {
        "compose": ("u64", "u64", "u64", "u64", "words", "word_buffer"),
    }, ("vesperglass",))


def compose(width, height, layers, *, pointer=None):
    def word(value):
        if type(value) is not int or not 0 <= value <= OFFSCREEN:
            raise ValueError("invalid layer descriptor")
        return value

    x, y = pointer if pointer is not None else (OFFSCREEN, OFFSCREEN)
    if len(layers) > LIMIT:
        raise ValueError("too many donations")
    data = bytearray(len(layers)*ROW.size)
    for i, layer in enumerate(layers):
        ref = 0 if layer.parent is None else 1+word(layer.parent)
        fields = layer.owner, layer.host, ref, layer.z, layer.x, layer.y, layer.width, layer.height
        ROW.pack_into(data, ROW.size*i, *map(word, fields))
    result = bytearray(len(data)+8)
    n = engine().call("compose", word(width), word(height), word(x), word(y), bytes(data), result)
    if n != len(layers)+1:
        raise PermissionError("display transaction rejected")
    selected, = unpack_from("<Q", result)
    placements = tuple(Placement(*r) for r in ROW.iter_unpack(result[8:]))
    return Transaction(placements, next((r for r in placements if r.index+1 == selected), None))

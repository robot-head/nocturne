"""Line, source and protocol coordinates computed in Vesper."""
from functools import lru_cache
from struct import Struct
from typing import NamedTuple

import local_library

LEAF = 4096
WIDTH = 16
WORDS = Struct("<6Q2qQ")
BYTES, SCALAR, UTF16, LINES = range(4)


class Summary(NamedTuple):
    size: int
    chars: int
    units: int
    lines: int
    column: int
    column16: int
    balance: int
    trough: int
    clock: int


ZERO = Summary(*(0,)*9)


@lru_cache(maxsize=1)
def engine():
    return local_library.load("folio/summary", "rope", {
        "leaf": ("bytes", "u64", "word_buffer"),
        "changed": ("words", "u64", "words", "word_buffer"),
        "branch": ("words", "word_buffer"),
        "offset": ("bytes", "u64", "u64"),
    }, ("folio/metrics", "folio/nodes"))


def leaf(data, tick=0):
    if type(tick) is not int or not 0 <= tick < 1 << 64 or len(data) > LEAF:
        raise ValueError("invalid leaf size or timestamp")
    result = bytearray(WORDS.size)
    if not engine().call("leaf", data, tick, result):
        raise ValueError("source is not well-formed UTF-8")
    return Summary(*WORDS.unpack(result))


def branch(rows):
    if not 1 <= len(rows) <= WIDTH:
        raise ValueError("invalid branch width")
    data = b"".join(WORDS.pack(*item) for item in rows)
    result = bytearray(WORDS.size)
    if not engine().call("branch", data, result):
        raise ValueError("inconsistent child metrics")
    return Summary(*WORDS.unpack(result))


def offset(data, mode, point):
    if type(point) is not int or not 0 <= point <= len(data):
        raise IndexError("offset outside leaf")
    if mode == BYTES:
        if point < len(data) and data[point] & 0xc0 == 0x80:
            raise ValueError("offset inside UTF-8 encoding")
        return point
    if mode not in (SCALAR, UTF16, LINES):
        raise ValueError("unknown text coordinate")
    value = engine().call("offset", data, mode, point)
    if not value:
        raise ValueError("offset outside text or inside a character")
    return value-1


def changed(rows, at, child):
    if type(at) is not int or not 0 <= at < len(rows) <= WIDTH:
        raise ValueError("invalid child index")
    data = b"".join(WORDS.pack(*item) for item in rows)
    result = bytearray(WORDS.size)
    if not engine().call("changed", data, at, WORDS.pack(*child), result):
        raise ValueError("invalid branch replacement")
    return Summary(*WORDS.unpack(result))

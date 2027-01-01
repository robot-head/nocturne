"""Read the validated Vesh syntax tree emitted by @nocturne/vesh-syntax."""
from dataclasses import dataclass
from enum import IntEnum
from functools import lru_cache
import struct

import local_library

TOKEN = struct.Struct("<III")
NODE = struct.Struct("<IIII")
EXPORTS = {"scan": ("bytes", "buffer"), "parse": ("bytes", "buffer", "buffer")}
ERRORS = {
    1: "source exceeds 64 KiB or contains invalid UTF-8 or control characters",
    2: "unsupported shell operator",
    3: "unterminated literal or invalid escape",
    4: "expected a variable name",
    5: "more than 4096 tokens",
    6: "implicit word concatenation is disabled",
    7: "invalid Vesh statement",
    8: "syntax tree exceeds 8192 nodes",
}


class Kind(IntEnum):
    STOP = 1
    WORD = 2
    STRING = 3
    VAR = 4
    PATH = 5
    FLAG = 6
    SECRET = 7
    ROW = 10
    TILE = 11
    LEGACY = 12
    DIAG = 13
    WRITE = 14
    APPEND = 15
    READ = 16
    ARM = 17
    GRANTS = 20
    END_GRANTS = 21
    BLOCK = 22
    END_BLOCK = 23
    ARGS = 24
    END_ARGS = 25
    EQUAL = 26
    COMMA = 27
    SCRIPT = 100
    LET = 101
    SPAWN = 102
    TRY = 103
    PIPE = 104
    COMMAND = 105
    FORK = 106
    BRANCH = 107
    GRANT = 108
    OPTION = 109
    ARGUMENT = 110
    REDIR = 111
    EDGE = 112
    TIME = 113


@dataclass(frozen=True, repr=False)
class Token:
    kind: Kind
    start: int
    end: int
    raw: str


@dataclass(frozen=True, repr=False)
class Node:
    kind: Kind
    first: int
    limit: int
    children: tuple
    source: tuple

    @property
    def tokens(self):
        return self.source[self.first:self.limit]

    @property
    def offset(self):
        if self.first == len(self.source):
            return self.source[-1].end if self.source else 0
        return self.source[self.first].start


class SyntaxFault(ValueError):
    def __init__(self, code, offset):
        self.code, self.offset = code, offset
        super().__init__(f"E_SYNTAX at byte {offset}: {ERRORS[code]}")


@lru_cache(maxsize=1)
def compiler():
    return local_library.load("services/syntax", "syntax", EXPORTS, ("services/conduit",))


def parse(text):
    raw = text.encode() if isinstance(text, str) else text
    if not isinstance(raw, bytes) or len(raw) > 65536:
        raise SyntaxFault(1, 0)
    tokens = bytearray(4096*TOKEN.size)
    tree = bytearray(8192*NODE.size)
    count = compiler().call("parse", raw, tokens, tree)
    if count >> 32:
        raise SyntaxFault(count >> 32, count & 0xffffffff)
    tag, begin, length, limit = NODE.unpack_from(tree)
    if not (tag == Kind.SCRIPT and begin == 0 and length <= 4096 and 0 < count == limit <= 8192):
        raise ValueError("malformed syntax root")
    source = []
    previous = 0
    for i in range(length):
        kind, start, end = TOKEN.unpack_from(tokens, i*TOKEN.size)
        if not (previous <= start < end <= len(raw)):
            raise ValueError("malformed token span")
        source.append(Token(Kind(kind), start, end, raw[start:end].decode()))
        previous = end
    source = tuple(source)

    def read(index, last, lo, hi, depth):
        code, start, end, stop = NODE.unpack_from(tree, index*NODE.size)
        if not (index < stop <= last and lo <= start <= end <= hi and depth <= 128):
            raise ValueError("malformed syntax interval")
        children = []
        child = index+1
        floor = start
        while child < stop:
            item, child = read(child, stop, floor, end, depth+1)
            children.append(item)
            floor = item.limit
        return Node(Kind(code), start, end, tuple(children), source), stop

    return read(0, count, 0, length, 0)[0]

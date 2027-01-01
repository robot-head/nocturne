"""Pack exact tag, ID and class symbols into Vesper's 16-lane selector tiles."""
from dataclasses import dataclass
from functools import lru_cache
import re
from struct import Struct, pack_into, unpack_from

import local_library
from lumen_dom import Invalid, MAX_NODES, render

WIDTH = 16
TILE = 160
SELECTOR = Struct("<4Q")
ITEM = Struct("<3Q")
POSITION = Struct("<2Q")
SYMBOL = r"[a-zA-Z_-][a-zA-Z0-9_-]*"
ATOM = re.compile(rf"(\*|{SYMBOL})?((?:[.#]{SYMBOL})*)")
PREFIX = re.compile(rf"([.#])({SYMBOL})")


@lru_cache(maxsize=1)
def engine():
    return local_library.load("lumen/style", "lumenstyle", {
        "cascade": ("words", "u64", "words", "word_buffer"),
        "tracks": ("words", "u64", "u64", "u64", "word_buffer"),
    }, ("prism/columns",))


@dataclass(frozen=True)
class Atom:
    tag: str
    identifier: str
    classes: tuple

    @classmethod
    def parse(cls, value):
        matched = ATOM.fullmatch(value)
        if not value or not matched:
            return None
        tag, rest = matched.groups()
        identifier, classes = "", []
        for op, symbol in PREFIX.findall(rest):
            if op == "#":
                if identifier:
                    return None
                identifier = symbol
            else:
                classes.append(symbol)
        if len(classes) > 2:
            return None
        return cls("" if tag in (None, "*") else tag.lower(), identifier, tuple(classes))

    @property
    def score(self):
        return (int(bool(self.identifier)), len(self.classes), int(bool(self.tag)))


def match(rows, atoms, *, parallel=None):
    """Return one arbitrary-width bit vector per distinct selector atom."""
    n = len(rows)
    if not atoms:
        return {}
    if not 1 <= n <= MAX_NODES or len(atoms) > 256:
        raise Invalid()
    tiles = (n+WIDTH-1)//WIDTH
    data = bytearray(tiles*TILE*8)
    symbols = {"": 0}
    def symbol(value):
        return symbols.setdefault(value, len(symbols))
    for i, row in enumerate(rows):
        classes = tuple(dict.fromkeys(row.attr("class").split()))
        if len(classes) > 8:
            raise Invalid()
        for column, value in enumerate((row.tag, row.attr("id"), *classes)):
            pos = (i//WIDTH*TILE+column*WIDTH+i%WIDTH)*8
            pack_into("<Q", data, pos, symbol(value))
    rules = bytearray(len(atoms)*SELECTOR.size)
    for j, atom in enumerate(atoms):
        classes = atom.classes+("",)*(2-len(atom.classes))
        SELECTOR.pack_into(rules, SELECTOR.size*j, symbol(atom.tag), symbol(atom.identifier),
                           *map(symbol, classes))
    length = tiles*len(atoms)*8
    if parallel is None:
        parallel = n > 256
    if parallel:
        hits = render(2, n, len(atoms), 1, data+rules, length)
    else:
        hits = bytearray(length)
        if engine().call("cascade", bytes(data), n, bytes(rules), hits) != n:
            raise Invalid()
    result = {}
    for i, atom in enumerate(atoms):
        bits = bytearray(2*tiles)
        for tile in range(tiles):
            mask, = unpack_from("<Q", hits, 8*(tile*len(atoms)+i))
            if mask >= 1 << min(WIDTH, n-tile*WIDTH):
                raise Invalid()
            pack_into("<H", bits, tile*2, mask)
        result[atom] = int.from_bytes(bits, "little")
    return result


def tracks(sizes, width, gap=0, columns=0):
    """Resolve (base, flex weight, minimum) to (start, width) in CSS pixels."""
    if not 1 <= len(sizes) <= MAX_NODES:
        raise Invalid()
    data = bytearray(ITEM.size*len(sizes))
    for i, row in enumerate(sizes):
        if len(row) != 3 or any(type(n) is not int or not 0 <= n <= 65535 for n in row):
            raise Invalid()
        ITEM.pack_into(data, i*ITEM.size, *row)
    if any(type(n) is not int or not 0 <= n <= 65535 for n in (width, gap, columns)):
        raise Invalid()
    result = bytearray(POSITION.size*len(sizes))
    if engine().call("tracks", bytes(data), width, gap, columns, result) != len(sizes):
        raise Invalid()
    return tuple(POSITION.iter_unpack(result))

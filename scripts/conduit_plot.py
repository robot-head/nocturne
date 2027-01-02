"""Draw a bounded unsigned series into a single TIL1 Conduit page."""
from array import array
from dataclasses import dataclass
from functools import lru_cache
from struct import unpack

from conduit import PATHS
import local_library

SAMPLES = 131072
BINS = 160
RECORD = 24


@lru_cache(maxsize=1)
def engine():
    return local_library.load("services/conduit/plot", "plot",
                              {"series": ("words", "u64", "buffer"),
                               "brush": ("u64", "u64", "u64", "u64", "word_buffer")})


def brush(low, high, top, bottom):
    result = bytearray(16)
    n = engine().call("brush", low, high, top, bottom, result)
    if n == 1:
        return None
    if n != 2:
        raise ValueError("invalid plot band")
    return unpack("<QQ", result)


@dataclass(frozen=True)
class Extent:
    count: int
    bins: int
    low: int
    high: int


def draw(lane, values, budget=BINS):
    """Consume a bounded iterator once. Never publish a prefix on failure."""
    if type(budget) is not int or not 1 <= budget <= BINS:
        raise ValueError("invalid plot budget")
    column = array("Q")
    for v in values:
        if len(column) == SAMPLES or type(v) is not int or not 0 <= v < 1 << 64:
            raise ValueError("expected a bounded unsigned column")
        column.append(v)
    if not column:
        raise ValueError("empty plot")

    def write(page):
        with memoryview(column).toreadonly() as source:
            paths = engine().call("series", source, budget, page)
        if not paths:
            raise ValueError("Vesper rejected plot")
        return paths, paths*RECORD

    k = min(len(column), budget)
    extent = Extent(len(column), k, min(column), max(column))
    lane.produce(PATHS, (2*k-1)*RECORD, write)
    return extent

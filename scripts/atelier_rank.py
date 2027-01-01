"""Rank local expression proposals without transferring source or model authority."""
from dataclasses import dataclass
from enum import IntEnum
from functools import lru_cache
import math
from struct import pack, unpack

from local_library import load
from local_program import sources
from rv64 import ROOT


class Mark(IntEnum):
    Consistent = 0
    TypeMismatch = 1
    LinearityUnspent = 2
    GradeExceeded = 3
    ModeMismatch = 4
    ModelMismatch = 5


@dataclass(frozen=True, slots=True)
class Context:
    expected: int
    obligations: int
    fuel: int
    stack: int
    model: int = 0

    def event(self, family):
        require(type(family) is int and 0 <= family < 64)
        return ((self.expected & 63) << 6) | family


@dataclass(frozen=True, slots=True)
class Proposal:
    actual: int
    consumed: int
    fuel: int
    stack: int
    model: int
    modes_ok: bool
    family: int = 0
    features: int = 0
    logit: float = 0.0


@dataclass(frozen=True, slots=True)
class Decision:
    mark: Mark
    score: float | None


def require(valid):
    if not valid:
        raise ValueError("invalid completion batch")


# Four signed Q8 projections, encoded with a bias of 512. Initial features
# represent lexical locality, availability, cost, and the shape of the term.
NEUTRAL = (512,)*64
DEFAULT = (
    704, 640, 576, 544, *(512,)*12,
    *(512,)*4, 704, 640, 576, 544, *(512,)*8,
    *(512,)*8, 384, 448, 480, 496, *(512,)*4,
    *(512,)*12, 576, 544, 496, 480,
)


@lru_cache(maxsize=1)
def engine():
    pkg = "atelier/ranker"
    deps = tuple(p.parent for p in sources(pkg) if p.name == "Loom.toml" and p.parent != ROOT/pkg)
    return load(pkg, "ranker", {"rank": ("words", "words", "words", "word_buffer")}, deps)


def words(values):
    require(all(type(n) is int and 0 <= n < 1 << 64 for n in values))
    return pack(f"<{len(values)}Q", *values)


def rank(context, candidates, events=(), weights=DEFAULT):
    """Review one snapshot, returning one decision per input in input order."""
    require(1 <= len(candidates) <= 64 and len(events) <= 128 and len(weights) == 64)
    header = words((context.expected, context.obligations, context.fuel, context.stack,
                    context.model, context.expected & 63, *weights))
    rows = []
    for p in candidates:
        require(type(p.modes_ok) is bool and type(p.logit) is float and math.isfinite(p.logit))
        rows.extend((p.actual, p.consumed, p.fuel, p.stack, p.model, int(p.modes_ok),
                     p.family, p.features, unpack("<Q", pack("<d", p.logit))[0]))
    output = bytearray(16*len(candidates))
    count = engine().call("rank", header, words(events), words(rows), output)
    require(count == len(candidates))
    decisions = []
    for at in range(0, len(output), 16):
        mark, score = unpack("<Qd", output[at:at+16])
        require(math.isfinite(score) and 0 <= score < 9 and (not mark or score == 0))
        decisions.append(Decision(Mark(mark), score if not mark else None))
    return tuple(decisions)

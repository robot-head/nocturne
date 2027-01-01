"""The in-process semantic query. Only immutable UTF-8 bytes cross the WIT boundary."""
from dataclasses import dataclass
from functools import lru_cache
from struct import unpack_from

import wasmtime as w
from isolated import Isolated

from atelier_front import Span, boundary
from local_program import build

MAX_INPUT = 1 << 18
MAX_REPLY = 4 << 20
MAX_FUEL = 1 << 34


@dataclass(frozen=True, slots=True)
class Label:
    span: Span
    message: str


@dataclass(frozen=True, slots=True)
class Finding:
    code: str
    message: str
    span: Span
    related: tuple[Label, ...]
    help: str


@dataclass(frozen=True, slots=True)
class Report:
    findings: tuple[Finding, ...] = ()
    refusal: str = ""

    @property
    def clean(self):
        return not self.findings and not self.refusal


def require(valid):
    if not valid:
        raise ValueError("invalid checker fields")


def decode(data, source):
    """Read checked_all's fields. Validate every span, tag and optional payload."""
    require(0 < len(data) <= MAX_REPLY)
    if data[:1] == b"X":
        return Report(refusal=data[1:].decode("utf-8") or "checker declined")
    require(data[:1] == b"F")
    pos = 1

    def word(bound):
        nonlocal pos
        require(pos+8 <= len(data))
        n = unpack_from("<Q", data, pos)[0]
        pos += 8
        require(n <= bound)
        return n

    def string():
        nonlocal pos
        start = pos+8
        size = word(len(data)-start)
        pos += size
        return data[start:pos].decode("utf-8")

    def span():
        row = Span(word(len(source)), word(len(source)))
        require(row.start <= row.end and boundary(source, row.start) and boundary(source, row.end))
        return row

    findings = []
    for _ in range(word(16384)):
        code, msg, at = string(), string(), span()
        require(code and len(code) <= 64)
        related = tuple(Label(span(), string()) for _ in range(word(4096)))
        hint = string() if word(1) else ""
        findings.append(Finding(code, msg, at, related, hint))
    require(pos == len(data))
    return Report(tuple(findings))


class Checker(Isolated):
    def __init__(self):
        super().__init__(build("atelier/checker", component=True))

    def query(self, source, *, fuel=MAX_FUEL):
        if type(source) is str:
            source = source.encode("utf-8")
        if type(source) is not bytes:
            raise TypeError("expected an immutable UTF-8 revision")
        if len(source) > MAX_INPUT:
            return Report(refusal="checker source limit")
        if type(fuel) is not int or not 0 < fuel <= MAX_FUEL:
            raise ValueError("invalid checker fuel")
        try:
            source.decode("utf-8")
            return decode(self.call(source, fuel), source)
        except (w.Trap, w.WasmtimeError):
            return Report(refusal="checker failed or exceeded its resource limit")
        except ValueError:
            return Report(refusal="unavailable checker fields")


@lru_cache(maxsize=1)
def checker():
    return Checker()

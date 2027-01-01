"""Evaluate one standalone Vesper Boolean unit against an immutable draft."""
from dataclasses import dataclass
from functools import lru_cache
import re

import wasmtime as w

from atelier_checker import Isolated, MAX_FUEL, MAX_INPUT, build


@dataclass(frozen=True, slots=True)
class Verdict:
    passed: bool
    status: str
    detail: str = ""


class Unit(Isolated):
    def __init__(self):
        super().__init__(build("atelier/unit", component=True))

    def test(self, source, entry, *, fuel=MAX_FUEL):
        if type(source) is not bytes or not 0 < len(source) <= MAX_INPUT:
            raise ValueError("expected a bounded source snapshot")
        source.decode("utf-8")
        if type(entry) is not str or not re.fullmatch(r"test_[a-zA-Z0-9_]{1,123}", entry):
            raise ValueError("expected a named unit test")
        if type(fuel) is not int or not 0 < fuel <= MAX_FUEL:
            raise ValueError("invalid test budget")
        try:
            packet = self.call(bytes([len(entry)]) + entry.encode() + source, fuel)
        except (w.Trap, w.WasmtimeError, ValueError):
            return Verdict(False, "resource limit or trap")
        if not packet or len(packet) > 16385:
            return Verdict(False, "no answer")
        status = {1: "returned", 2: "failed", 3: "declined", 5: "diagnostics",
                  6: "lowering", 7: "syntax"}
        # Vesper's default test lane also accepts unit and Ok(...). Workspace
        # plans explicitly request a Boolean assertion, so require true.
        return Verdict(packet == b"\x01true", status.get(packet[0], "unknown"),
                       packet[1:].decode("utf-8", "backslashreplace"))


@lru_cache(maxsize=1)
def unit():
    return Unit()

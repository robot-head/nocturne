"""Semantic identities and the live generation head."""
from dataclasses import dataclass
from functools import lru_cache
import struct

import local_library


@lru_cache(maxsize=1)
def engine():
    return local_library.load("astral/realisation", "realisation", {
        "cutoff": ("words", "words"), "satisfies": ("u64", "u64"),
        "transition": ("word_buffer", "u64", "u64"),
    }, ("astral/profile",))


def satisfies(ceiling, required):
    return bool(engine().call("satisfies", ceiling, required))


@dataclass(frozen=True)
class Realisation:
    root: bytes
    cbom: int
    stamp: int

    def trace(self):
        if len(self.root) != 32:
            raise ValueError("expected a full Castore root")
        return self.root + struct.pack("<QQ", self.cbom, self.stamp)

    def reusable(self, other):
        return bool(engine().call("cutoff", self.trace(), other.trace()))


@dataclass(frozen=True)
class Profile:
    current: int = 0
    previous: int = 0
    epoch: int = 0

    def encode(self):
        return struct.pack("<QQQ", self.current, self.previous, self.epoch)

    @classmethod
    def decode(cls, data):
        if len(data) != 24:
            raise ValueError("invalid profile record")
        head = cls(*struct.unpack("<QQQ", data))
        if head != cls() and head.switch(head.current) != head:
            raise ValueError("inconsistent profile")
        return head

    def switch(self, selected, *, expected=None):
        draft = bytearray(self.encode())
        epoch = self.epoch if expected is None else expected
        if not engine().call("transition", draft, epoch, selected):
            raise ValueError("invalid generation or stale profile")
        return Profile(*struct.unpack("<QQQ", draft))

    def rollback(self):
        return self.switch(self.previous)

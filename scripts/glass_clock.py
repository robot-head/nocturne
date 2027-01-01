"""Wall-clock pacing for the 120 Hz VesperGlass scheduler."""
from functools import lru_cache
from struct import Struct
from time import monotonic_ns

import local_library

STATE = Struct("<3Q")


@lru_cache(maxsize=1)
def engine():
    return local_library.load("vesperglass/frame", "frames", {
        "elapsed": ("u64",), "due": ("u64", "u64"),
        "next_frame": ("u64", "u64", "u64", "u64", "word_buffer"),
    }, ("vesperglass/cadence",))


class Clock:
    def __init__(self, now=monotonic_ns):
        self.now = now
        self.engine = engine()
        self.epoch = now()
        self.tick = self.missed = 0

    def until_next(self):
        return max(0, self.engine.call("due", self.epoch, self.tick+1)-self.now())

    def advance(self, focus, dirty):
        delta = self.now()-self.epoch
        if not 0 <= delta < 1 << 64:
            raise ValueError("clock moved outside its epoch")
        actual = self.engine.call("elapsed", delta)
        if actual <= self.tick:
            return None
        # All 64 dirty bits drain in at most 64 steps. A suspended display
        # may skip whole minutes, without constructing a chain of old frames.
        count = min(64, actual-self.tick)
        state = bytearray(STATE.size)
        if not self.engine.call("next_frame", actual-count, focus, dirty, count, state):
            raise ValueError("frame transition refused")
        tick, owner, remaining = STATE.unpack(state)
        if (tick, owner) != (actual, focus):
            raise ValueError("unexpected frame state")
        self.missed += actual-self.tick-1
        self.tick = tick
        return remaining

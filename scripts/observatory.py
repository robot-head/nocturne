"""Read-only session projection of Prism's supervisor and span ring."""
from functools import lru_cache
from struct import Struct
import weakref

import local_library
from wallet import Right


SAMPLE = Struct("<6Q")
COUNTERS = Struct("<4Q")
SYS, TRACE = Right.SYSSTAT, Right.TRACE


@lru_cache(maxsize=1)
def engine():
    return local_library.load("observatory", "observatory", {"refresh": ("words", "word_buffer")},
                              ("prism/pulse-top",))


def summarize(tasks, history):
    counters, previous = bytearray(), bytearray()
    for row in tasks:
        counters += COUNTERS.pack(row["fuel"], row["stack"], row["escrow"], row["cache"])
        previous += history.get(row["job"], bytes(SAMPLE.size))
    count = engine().call("refresh", bytes(counters), previous)
    if count != len(tasks)+1:
        raise ValueError("Task sample outside the session budget")
    updated = {}
    for row, sample in zip(tasks, SAMPLE.iter_unpack(previous), strict=True):
        key = row["job"]
        row["samples"], row["fuel"], row["stack"], row["escrow"], row["cache"], row["trend"] = sample
        updated[key] = SAMPLE.pack(*sample)
    return updated


class Sampler:
    def __init__(self, console):
        self._console = console
        self._history = {}
        self._front = None

    def authority(self):
        runtime = self._console.runtime
        source = runtime.observer
        if not source:
            return 0, 0
        return source.domain, runtime.wallet.rights & (SYS | (TRACE if source.ring else 0))

    def clear(self):
        self._history.clear()
        self._front = None

    def read(self, authority):
        runtime = self._console.runtime
        source = runtime.observer
        if authority != self.authority():
            raise PermissionError("Session changed")
        tasks = spans = ()
        if authority[1] & SYS:
            current = runtime.foreground
            if self._front is None or self._front() is not current:
                self._history.pop(0, None)
                self._front = weakref.ref(current)
            tasks = tuple(source._snapshot(runtime, False))
            if tasks and tasks[0]["job"] == 0 and not self._console.busy:
                tasks[0]["state"] = "idle"
            self._history = summarize(tasks, self._history)
        if authority[1] & TRACE:
            ring = source.ring
            if ring:
                spans = tuple(reversed(list(ring.read())))
        if authority != self.authority():
            self.clear()
            raise PermissionError("Session changed")
        return tasks, spans

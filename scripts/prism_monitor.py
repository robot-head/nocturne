"""Session-local job ledgers and native trace pages. No PID or command arguments."""
from collections import deque
from contextlib import contextmanager
from functools import lru_cache
import secrets
import struct
from threading import Lock
from time import monotonic_ns

import local_library
from oxbow import BLOCK
from prism_order import packed
from prism_schema import CliDiag, TOOLS
from prism_stream import Stream
from semisolate import Layer
from wallet import Right


TASK = struct.Struct("<7Q")
ROW = struct.Struct("<6Q")
SIZE = 256
MAX = (1 << 64)-1
BASE = (*TOOLS, "fork", "sysinfo", "help", "history", "await_job", "cancel_job",
        "adopt_daemon", "undo", "commit", "discard", "diff", "exit")
CODES = BASE+tuple(k+".batch" for k in BASE)
STATES = ("", "running", "completed", "stopped", "failed", "adopted")
OUTCOMES = ("ok", "failed", "cancelled")
EXPORTS = {"publish": ("word_buffer",)+("u64",)*6,
           "collect": ("words", "u64", "u64", "u64", "word_buffer"),
           "tasks": ("words", "u64", "u64", "word_buffer")}


@lru_cache(maxsize=1)
def engine():
    return local_library.load("prism/observer", "observe", EXPORTS)


@lru_cache(maxsize=1)
def meter():
    return local_library.load("prism/pulse-top/bridge", "meter", {"trend": ("u64",)*2},
                              ("prism/pulse-top",))


class Ring:
    def __init__(self, domain):
        self.domain = domain
        self.lock = Lock()
        self.words = bytearray(16+ROW.size*SIZE)
        struct.pack_into("<Q", self.words, 0, domain)
        self._core = engine()

    def publish(self, job, stage, start, duration, outcome):
        code = CODES.index(stage)+1
        with self.lock:
            return self._core.call("publish", self.words, self.domain, job, code, start,
                                   duration, outcome)

    def read(self, since=0, limit=SIZE):
        reply = bytearray(ROW.size*min(limit, SIZE))
        with self.lock:
            count = self._core.call("collect", bytes(self.words), self.domain, since, limit, reply)
        if not 1 <= count <= SIZE+1:
            raise CliDiag("E_WIRE_CORRUPT", 0, "invalid span ring")
        for seq, job, code, start, duration, outcome in ROW.iter_unpack(reply[:(count-1)*ROW.size]):
            if not 1 <= code <= len(CODES) or outcome >= len(OUTCOMES):
                raise CliDiag("E_WIRE_CORRUPT", 0, "unknown span discriminator")
            yield dict(sequence=seq, job=job, stage=CODES[code-1], start_ns=start,
                       duration_ns=duration, outcome=OUTCOMES[outcome])


class Observer:
    def __init__(self, rights):
        self.domain = secrets.randbits(64) or 1
        self.ring = Ring(self.domain) if rights & Right.TRACE else None
        self.retired = deque(maxlen=256)

    @contextmanager
    def span(self, run, name):
        task = run.task
        task.stack = max(task.stack, run.depth+1)
        start, status = monotonic_ns(), 0
        try:
            yield
        except BaseException as exc:
            status = 2 if isinstance(exc, KeyboardInterrupt) or getattr(
                exc, "code", None) in ("E_CANCEL", "E_TIMEOUT") else 1
            raise
        finally:
            if isinstance(run.mount, Layer):
                with run.mount._lock:
                    task.escrow = max(task.escrow, len(run.mount._staged)*BLOCK)
            if self.ring:
                self.ring.publish(task.number, name, start, monotonic_ns()-start, status)

    def _snapshot(self, runtime, active):
        rows = bytearray()

        def add(task, adopted=False):
            state = "adopted" if adopted and task.status == "running" else task.status
            rows.extend(TASK.pack(self.domain, task.number, STATES.index(state), task.checkpoints,
                                  task.stack, task.escrow, task.cache))

        add(runtime.foreground)
        for job in tuple(runtime.jobs.values()):
            add(job.task)
        for job in runtime.daemons:
            add(job.task, True)
        if not active:
            for task in tuple(self.retired):
                add(task)
        output = bytearray(len(rows)//TASK.size * ROW.size)
        result = engine().call("tasks", bytes(rows), self.domain, int(active), output)
        if not 0 < result <= 1025:
            raise CliDiag("E_LIMIT", 0, "task snapshot budget exceeded")
        for job, state, fuel, stack, escrow, cache in ROW.iter_unpack(output[:(result-1)*ROW.size]):
            yield dict(job=job, state=STATES[state], fuel=fuel, stack=stack, escrow=escrow, cache=cache)

    def dispatch(self, runtime, stage, run):
        args = stage.args
        if stage.name == "trace-span":
            if stage.wallet.rights != Right.TRACE or not self.ring:
                raise PermissionError()
            rows = self.ring.read(args.get("since", 0), args.get("limit", SIZE))
            return Stream.table(stage.output, list(rows))
        if stage.wallet.rights != Right.SYSSTAT:
            raise PermissionError()
        if stage.name == "ps-cap":
            return Stream.table(stage.output, list(self._snapshot(runtime, args.get("active", False))))

        def samples():
            prior = {}
            core = meter()
            for tick in range(1, 1+args.get("samples", 1)):
                run.task.check()
                for item in self._snapshot(runtime, True):
                    job, charge = item["job"], item["fuel"]
                    trend = core.call("trend", prior.get(job, charge), charge)
                    prior[job] = trend
                    yield item | dict(sample=tick, trend=trend)

        return Stream(stage.output, packed(stage.output, samples()))

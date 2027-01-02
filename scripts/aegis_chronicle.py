"""Bind a Tier 1 launch and its reflected Linux calls to an Atelier Chronicle."""
import os
from pathlib import Path
from struct import Struct, pack
from tempfile import NamedTemporaryFile

from blake3 import blake3

from astral_manifest import check
from chronicle import Diverged, MAX_BYTES, Op, Record, Replay, Trace
from rv64 import ROOT

SOURCE = (ROOT/"aegis/sentry/src/lib.ves").read_bytes()
ENTER = SOURCE.index(b"pub fn dispatch(")
SERVICE = SOURCE.index(b"fn service(")
LEAVE = SOURCE.index(b"if op == 93")
# Register number, six raw arguments, return value and virtual clock.
CALL = Struct("<9Q")
THREAD_CALL = Struct("<13Q")
MAX_CALLS = 4096
TAG = b"\nNOC-CALL-1\0"
THREAD_TAG = b"\nNOC-THREAD-1\0"


def save(path, packet):
    # Publish only a complete recording, private to the caller. Never
    # overwrite a recording, symlink or unrelated output.
    with NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(packet)
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, path)


class Session:
    """A single recording or a checked re-execution. No log reply grants authority."""
    def __init__(self, trace=None):
        self.record = Record(SOURCE) if trace is None else None
        self.replay = Replay(trace) if trace is not None else None
        self.seed = trace.events[0].reply if trace else os.urandom(16)
        check(len(self.seed) == 16, "bad Linux stack seed")
        self.bound = False
        self.count = 0
        self.thread = 1
        self.threaded = False
        self.root = None

    @classmethod
    def load(cls, path, root):
        check(len(root) == 64, "expected a 64-digit Chronicle root")
        with Path(path).open("rb") as f:
            packet = f.read(MAX_BYTES+1)
        return cls(Trace.load(SOURCE, packet, bytes.fromhex(root)))

    def _event(self, op, capsule, site, request, reply):
        if self.replay:
            if self.replay.call(op, capsule, site, request) != reply:
                raise Diverged(self.replay.tick)
        else:
            self.record.call(op, capsule, site, request, lambda: reply)

    def bind(self, package, profile):
        check(not self.bound and len(package) == 32, "invalid Linux trace launch")
        self._event(Op.SYSCALL, 1, ENTER, b"Linux/1"+package+blake3(profile).digest(), self.seed)
        self.bound = True

    def step(self, raw, *, threaded=False):
        check(self.bound and self.count < MAX_CALLS and len(raw) == (THREAD_CALL if threaded else CALL).size
              and self.root is None, "invalid Linux trace step")
        if threaded:
            # The service's return and the selected thread's resume value
            # differ on clone, a blocking call or a context switch.
            issuer, selected, phase, _ = THREAD_CALL.unpack(raw)[9:]
            check(issuer == self.thread and 0 < issuer <= 0x3fffffff
                  and selected <= 0x3fffffff and phase <= 3
                  and (selected or phase >= 2) and (phase != 3 or selected == 0),
                  "invalid Linux thread transition")
            self._event(Op.SYSCALL, 2, SERVICE, raw[:56]+raw[72:80], raw[56:72]+raw[80:])
            self.thread = selected
            self.threaded = True
        else:
            check(not self.threaded, "missing Linux thread transition")
            self._event(Op.SYSCALL, 2, SERVICE, raw[:56], raw[56:])
        self.count += 1

    def finish(self, result, expected):
        check(self.bound and self.count == expected and self.count > 0
              and (not self.threaded or self.thread == 0)
              and self.root is None, "incomplete Linux trace")
        end = pack("<BIII", 1, result.status, len(result.stdout), len(result.stderr))
        self._event(Op.ASSERT, 1, LEAVE, end+blake3(result.stdout+result.stderr).digest(), b"")
        if self.replay:
            self.replay.finish()
            self.root = self.replay.trace.root
        else:
            self.packet, self.root = self.record.seal()

    def write(self, path):
        check(self.root and self.record, "incomplete Linux trace")
        save(Path(path), self.packet)

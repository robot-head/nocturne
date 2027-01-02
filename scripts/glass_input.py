"""Private compositor endpoint for the Vesper seat.

On a hosted desktop a hardware event is whatever arrives on the display
host's input queue. The host, its event routing and this adapter are in
the trusted path. Portable clients never receive the worker descriptor.
"""
from dataclasses import dataclass
from enum import IntEnum
from functools import lru_cache
import select
import struct
import subprocess

import local_program


@lru_cache(maxsize=1)
def worker():
    return local_program.build("vesperglass/input")


class Gesture(IntEnum):
    ATTENTION = 1
    COPY = 2
    PASTE = 3
    CANCEL = 4
    DRAG = 5
    DROP = 6


@dataclass(frozen=True)
class Focus:
    owner: int
    serial: int


@dataclass(frozen=True)
class Offer:
    source: Focus
    revision: int
    drag: bool


NONE = Focus(0, 0)
WIRE = struct.Struct("<10Q")


class Seat:
    def __init__(self):
        self._process = subprocess.Popen([worker()], stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, bufsize=0)
        self._focus = NONE
        self._serial = 0
        self._offer = None
        self._xray = False

    @property
    def xray(self):
        return self._xray

    @property
    def focus(self):
        return self._focus

    @property
    def offer(self):
        return self._offer

    def _dispatch(self, action, target, first=0, second=0, revision=0, current=0):
        offer = self._offer or Offer(NONE, 0, False)
        row = (action, target.owner, target.serial, first, second, revision,
               offer.source.owner, offer.source.serial, current, int(offer.drag))
        return self._send(row)

    def _send(self, row):
        if not all(type(n) is int and 0 <= n < 1 << 64 for n in row):
            raise ValueError("invalid seat message")
        process = self._process
        if process is None:
            raise RuntimeError("input revoked")
        try:
            if process.stdin.write(WIRE.pack(*row)) != WIRE.size:
                raise BrokenPipeError("truncated event")
            if not select.select([process.stdout], [], [], 10)[0]:
                raise TimeoutError("unresponsive seat")
            reply = process.stdout.read(1)
            if len(reply) != 1 or reply[0] > 3:
                raise BrokenPipeError("invalid input reply")
            self._xray = bool(reply[0] & 2)
            return bool(reply[0] & 1)
        except BaseException:
            self.close()
            raise

    def select(self, target):
        if not self._dispatch(1, target):
            raise PermissionError("seat rejected focus")
        self._focus = target

    def revoke(self, target):
        if not self._dispatch(2, target):
            raise PermissionError("failed to revoke surface")
        if self._focus == target:
            self._focus = NONE
        if self._offer and self._offer.source == target:
            self._offer = None

    def inject(self, sender, target):
        """The client-facing path only checks delivery to its own window."""
        return self._dispatch(3, target, sender)

    def advance(self):
        # Ordinary input also spends the offer's finite lifetime.
        self._serial += 1

    def physical(self, gesture, *, revision=0, current=0):
        """Return a one-use source grant only after worker-side redemption."""
        if not isinstance(gesture, Gesture):
            raise ValueError("unknown gesture")
        self.advance()
        granted = self._dispatch(4, self._focus, self._serial, int(gesture), revision, current)
        previous, self._offer = self._offer, None
        if self._xray and self._focus != NONE and revision and gesture in (Gesture.COPY, Gesture.DRAG):
            self._offer = Offer(self._focus, revision, gesture == Gesture.DRAG)
        if granted:
            if (gesture not in (Gesture.PASTE, Gesture.DROP) or previous is None
                    or (gesture == Gesture.DROP) != previous.drag or current != previous.revision):
                raise PermissionError("inconsistent transfer grant")
            return previous
        return None

    def physical_action(self, target, shown, request):
        """Display-side confirmation of a command in the focused X-Ray surface."""
        self.advance()
        if self._offer is not None:
            return False
        return self._dispatch(7, target, self._serial, shown, request)

    def _review(self, op, target, action):
        # The supervisor compares the entire immutable action including
        # its 256-bit digest. The worker also checks a short label, file
        # count, folder rights, parent epoch and compositor request ID.
        label = int(action.root[:16], 16)
        return self._send((op, target.owner, target.serial, self._serial,
                           action.request, label, action.generation, action.count,
                           int(action.required), 0))

    def preview(self, target, shown):
        return self._offer is None and self._review(8, target, shown)

    def physical_review(self, target, proposal):
        self.advance()
        return self._offer is None and self._review(9, target, proposal)

    def lock(self):
        if not self._dispatch(5, NONE):
            raise PermissionError("seat did not lock")
        self._offer, self._focus = None, NONE

    def confirm(self, expected, received):
        return self._dispatch(6, NONE, expected, received)

    def close(self):
        self._offer, self._focus = None, NONE
        process, self._process = self._process, None
        if process:
            process.stdin.close()
            process.stdout.close()
            try:
                result = process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise
            if result:
                raise RuntimeError("seat queue failed")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

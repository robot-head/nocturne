"""Translate checked layout records to a proposal for a display backend."""
from dataclasses import dataclass
from functools import lru_cache
import select
import struct
import subprocess

import local_program


@lru_cache(maxsize=1)
def worker():
    return local_program.build("vesperglass/planes")


def intersects(a, b):
    return (a.x < b.x+b.width and b.x < a.x+a.width
            and a.y < b.y+b.height and b.y < a.y+a.height)


@dataclass(frozen=True)
class Plan:
    primary: tuple
    overlays: tuple


class Picker:
    def __init__(self):
        self.serial = 0
        self.process = subprocess.Popen([worker()], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, bufsize=0)

    def _receive(self):
        if not select.select([self.process.stdout], [], [], 10)[0]:
            raise TimeoutError("display controller did not respond")
        data = self.process.stdout.read(8)
        if len(data) != 8:
            raise BrokenPipeError("incomplete plane selection")
        return struct.unpack("<Q", data)[0]

    def plan(self, layout, *, available=(), opaque=(), align=16, xray=False):
        """Only the host driver supplies available and fully opaque donor indices."""
        if (type(align) is not int or align <= 0 or align & (align-1)
                or type(xray) is not bool or self.process is None):
            raise ValueError("invalid display controller state")
        offered, solid = set(available), set(opaque)
        if not offered.union(solid) <= {p.index for p in layout.paint}:
            raise ValueError("unknown display donor")
        live = aligned = full = covered = 0
        for i, p in enumerate(layout.paint):
            bit = 1 << p.index
            if p.index in offered:
                live |= bit
            if all(v % align == 0 for v in (p.x, p.y, p.width, p.height)):
                aligned |= bit
            if p.index in solid:
                full |= bit
            if any(intersects(p, higher) for higher in layout.paint[i+1:]):
                covered |= bit
        self.serial += 1
        data = struct.pack("<6Q", 2 if xray else 1, live, aligned, full, covered, self.serial)
        if self.process.stdin.write(data) != len(data) or self._receive() != self.serial:
            raise BrokenPipeError("out of sequence plane proposal")
        mask = self._receive()
        if (mask and xray) or mask & ~(live & aligned & full & ~covered):
            raise PermissionError("ineligible overlay proposed")
        return Plan(tuple(p for p in layout.paint if not mask & (1 << p.index)),
                    tuple(p for p in layout.paint if mask & (1 << p.index)))

    def close(self):
        process, self.process = self.process, None
        if process:
            process.stdin.close()
            process.stdout.close()
            try:
                status = process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise
            if status:
                raise RuntimeError("plane selector did not drain")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

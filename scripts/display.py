"""One triple-buffered software plane with an isolated Vesper queue owner."""
from dataclasses import dataclass
from functools import lru_cache
import itertools
import mmap
import select
import struct
import subprocess
from threading import RLock

import local_program
from rendezvous import Protocol, complete, project

U64 = struct.Struct("<Q")
_planes = itertools.count(1)
MAX_FRAMES = 1048576


@lru_cache(maxsize=1)
def worker():
    return local_program.build("vesperglass/kms")


@dataclass(frozen=True)
class Presentation:
    plane: int
    epoch: int
    serial: int
    tick: int
    active: int
    recycled: int


class Plane:
    """Only trusted display sinks see the borrowed scanout view."""

    def __init__(self, width, height, *, epoch=1):
        if not all(type(n) is int and 1 <= n <= 4096 for n in (width, height)):
            raise ValueError("invalid display geometry")
        if type(epoch) is not int or not 0 < epoch < 1 << 64:
            raise ValueError("invalid incarnation")
        project(Protocol.DISPLAY)
        self.plane, self.epoch = next(_planes), epoch
        self.width, self.height = width, height
        self._serial = self._tick = 0
        self._front = 0
        self._drawing = False
        self._lock = RLock()
        self._queue = None
        self._buffers = []
        try:
            for _ in range(3):
                self._buffers.append(mmap.mmap(-1, width*height*4))
            self._queue = subprocess.Popen([worker()], stdin=subprocess.PIPE,
                                           stdout=subprocess.PIPE, bufsize=0)
            self._send(self.plane)
            self._send(self.epoch)
        except BaseException:
            self.close()
            raise

    def _send(self, word):
        if self._queue.stdin.write(U64.pack(word)) != U64.size:
            raise BrokenPipeError("short display request")

    def _receive(self):
        if not select.select([self._queue.stdout], [], [], 15)[0]:
            raise TimeoutError("display fence timed out")
        data = self._queue.stdout.read(U64.size)
        if len(data) != U64.size:
            raise BrokenPipeError("display queue stopped")
        return U64.unpack(data)[0]

    def present(self, paint, scanout, *, tick=None):
        """Paint a free buffer. The sink returns after latching the new plane."""
        with self._lock:
            tick = self._tick+1 if tick is None else tick
            if type(tick) is not int or not self._tick < tick < (1 << 64)-1:
                raise ValueError("out-of-order VBlank")
            if self._drawing or not self._queue or self._serial >= MAX_FRAMES:
                raise RuntimeError("no display credit")
            index = self._serial % 3
            self._drawing = True
            try:
                self._send(index+1)
                serial = self._receive()
                if serial != self._serial+1:
                    raise ValueError("wrong drawing fence")
                buffer = self._buffers[index]
                with memoryview(buffer) as drawing:
                    paint(drawing)
                self._send(serial)
                queued = self._receive()
                if queued != serial:
                    raise ValueError("display owner changed the offer")
                with memoryview(buffer).toreadonly() as visible:
                    scanout(visible)
                self._send(tick)
                retired = self._receive()
                if retired != self._front:
                    raise ValueError("retired the wrong buffer")
                complete(Protocol.DISPLAY, self.plane, serial, queued, tick)
                self._tick, self._front, self._serial = tick, index+1, serial
                return Presentation(self.plane, self.epoch, serial, tick, self._front, retired)
            except BaseException:
                self._shutdown(interrupted=True)
                raise
            finally:
                self._drawing = False

    def _shutdown(self, *, interrupted):
        process, self._queue = self._queue, None
        try:
            if process:
                process.stdin.close()
                try:
                    code = process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise
                finally:
                    process.stdout.close()
                if code != 0 and not (code == 2 and interrupted):
                    raise RuntimeError("display queue did not drain")
        finally:
            for buffer in self._buffers:
                buffer.close()
            self._buffers.clear()

    def close(self):
        with self._lock:
            if self._drawing:
                raise RuntimeError("cannot stop scanout inside a presentation")
            self._shutdown(interrupted=False)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

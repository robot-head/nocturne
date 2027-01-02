"""Coalesce display damage. Exactly one renderer owns a frame at a time."""
from concurrent.futures import ThreadPoolExecutor
from queue import Empty, Queue
from threading import Event

from glass_desktop import Presenter


class Pump:
    def __init__(self, presenter=None):
        self.presenter = presenter or Presenter()
        self.worker = ThreadPoolExecutor(1, thread_name_prefix="display")
        self.flight = None
        self.ready = Queue(maxsize=1)
        self.serial = 0
        self.closed = False

    def _offer(self, frame):
        # Borrow only until the main thread confirms that the display
        # copied this frame. A resize or shutdown also acknowledges it.
        latched = Event()
        self.ready.put((frame, latched))
        latched.wait()

    def submit(self, desk):
        if self.closed:
            raise RuntimeError("display was closed")
        if self.flight is not None or not desk.pending:
            return False
        scene = desk.scene()
        self.size = scene.width, scene.height
        self.mode = desk.desk.seat.xray
        self.review = getattr(desk, "review_frame", None)
        self.guest = getattr(desk, "linux_frame", None)
        self.flight = self.worker.submit(self.presenter.render, scene, desk.desk.front,
                                         desk.damage, self._offer)
        return True

    def poll(self, desk, sink):
        if self.flight is None:
            return
        current = self.size == (desk.desk.width, desk.desk.height) and desk.desk.seat.xray == self.mode
        if self.review is not None and self.review != desk.review():
            current = False
        if self._latch(sink if current else None) and hasattr(desk, "presented"):
            desk.presented(self.review)
            if self.guest is not None:
                desk.linux_presented(self.guest)
        if self.flight.done():
            done, self.flight = self.flight, None
            result = done.result()
            if result is None:
                desk.pending = True
            else:
                self.serial += 1

    def _latch(self, sink, timeout=0):
        try:
            frame, ack = self.ready.get(timeout=timeout)
        except Empty:
            return
        try:
            if sink:
                sink(*self.size, frame)
                return True
        finally:
            ack.set()

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            if self.flight:
                while not self.flight.done():
                    self._latch(None, .05)
                self.flight.result()
        finally:
            self.worker.shutdown()
            self.presenter.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

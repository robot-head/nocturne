"""Local history, one navigation worker and explicit compositor confirmation."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import hmac
from subprocess import SubprocessError
from threading import Event

from lumen_frames import FrameHost, Loader, START
from lumen_network import bind
from lumen_origin import Denied
from wallet import Right


@dataclass(frozen=True)
class Review:
    request: int
    surface: int
    tag: bytes = field(repr=False)
    source: str
    destination: str = field(repr=False)


class Browser:
    """Only the host UI can type addresses. Page clicks always use follow()."""
    def __init__(self, wallet, args):
        self.loader = Loader(wallet, bind(args, trusted_path=self._consume))
        if self.loader.broker.policy.origins and not wallet.rights & Right.NETWORK:
            raise Denied()
        if getattr(args, "servo", False):
            from lumen_servo import Servo
            self.loader.servo = Servo()
        elif getattr(args, "media", False):
            from lumen_codecs import Media
            self.loader.media = Media()
        self.pool = ThreadPoolExecutor(1, thread_name_prefix="lumen")
        self.future = self.cancel = self.root = self.host = None
        self.history, self.index = [], -1
        self.pending = self._receipt = None
        self.review = None
        self.width = 900
        self.error = ""
        self.stamp = 1

    @property
    def busy(self):
        return self.future is not None

    def _install(self, window, index):
        old = self.root
        self.root, self.host = window, FrameHost(window)
        if index is None:
            self.history[self.index+1:] = [window.address]
            self.history = self.history[-128:]
            self.index = len(self.history)-1
        else:
            self.index = index
        self.error = ""
        self.stamp += 1
        if old:
            old.close()

    def open(self, address=START):
        if self.root or self.busy:
            raise ValueError("initial page already selected")
        route = self.loader.direct(address)
        self._install(self.loader.load(route, self.width), None)

    def _start(self, route, index=None, action=None):
        if self.busy:
            self.loader.discard(route)
            raise ValueError("navigation already in progress")
        self.dismiss()
        self.error = ""
        self.cancel, self.destination = Event(), index
        self.future = self.pool.submit(self.loader.load, route, self.width, action=action, cancel=self.cancel)
        self.stamp += 1

    def poll(self):
        if not self.busy or not self.future.done():
            return False
        completed, self.future = self.future, None
        try:
            result = completed.result()
        except (ValueError, OSError, SubprocessError):
            self.error = "Navigation declined" if not self.cancel.is_set() else "Stopped"
            self.stamp += 1
        else:
            if self.cancel.is_set():
                result.close()
                self.stamp += 1
            else:
                self._install(result, self.destination)
        return True

    def direct(self, address):
        if self.busy:
            return
        self._start(self.loader.direct(address))

    def history_step(self, delta):
        index = self.index+delta
        if 0 <= index < len(self.history) and not self.busy:
            self._start(self.loader.direct(self.history[index]), index)

    def follow(self, view, href):
        if self.busy or not href:
            return
        self.dismiss()
        site = view.site
        if href.startswith("#"):
            site.seek(site.page.anchor_y(href[1:]), view.height)
            self.stamp += 1
            return
        route = self.loader.follow(site, href)
        if route.needs_intent:
            q = route.request
            self.pending = route
            self.review = Review(q.id, q.session.surface, q.tag, q.session.origin, q.target.url)
            self.stamp += 1
        else:
            self._start(route)

    def dismiss(self):
        if self.pending:
            self.loader.discard(self.pending)
            self.pending = self.review = None
            self.stamp += 1

    def stop(self):
        self.dismiss()
        if self.busy:
            self.cancel.set()
        self.error = ""

    def _consume(self, surface, tag):
        token, self._receipt = self._receipt, None
        return bool(token and token.surface == surface and hmac.compare_digest(token.tag, tag))

    def approve(self, seat, focus, shown):
        """Called only from the compositor keyboard path after successful scanout."""
        if (not shown or self.review != shown or not self.pending or not seat.xray
                or not seat.physical_action(focus, shown.request, self.pending.request.id)):
            raise Denied()
        self._receipt = shown
        try:
            action = self.loader.broker.policy.confirm(self.pending.request)
        finally:
            self._receipt = None
        route = self.pending
        self.review = self.pending = None
        self._start(route, action=action)

    def close(self):
        self.stop()
        self.pool.shutdown()
        self.poll()
        if self.root:
            self.root.close()
            self.root = self.host = None
        if self.loader.servo:
            self.loader.servo.close()
            self.loader.servo = None
        if self.loader.media:
            self.loader.media.close()
            self.loader.media = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

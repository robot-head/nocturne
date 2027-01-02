"""The trusted frame host. Only this host can pair child and parent views."""
from dataclasses import dataclass, field
from itertools import count
import os
from pathlib import Path
import re
from threading import Event
from time import monotonic
from urllib.parse import quote_from_bytes, unquote_to_bytes, urljoin

from glass_layout import Layer, compose
from glass_manager import Rect
from glass_render import MAX_GLYPHS, Scene
from lumen_crypto import SubtleCrypto
from lumen_dom import Invalid, worker
from lumen_flow import Page
from lumen_type import MAX_WORDS
from lumen_html import document
from lumen_network import Broker
import lumen_reflow
import lumen_style
import rendezvous
from lumen_media import MAX_FRAME
from lumen_origin import Authority, Denied, FRAME, NAVIGATE, Request, Session, gate, parse_url
from wallet import RO, relative

ROOT = Path(__file__).resolve().parents[1]/"lumen"/"pages"
START = "lumen:home"
BUILTIN = frozenset({"home", "origins", "layout", "workspace"})
INTERNAL = "https://pages.lumen.invalid"
PRIVATE = "https://files.lumen.invalid"
DEPTH = 8
VIEWS = 32
MAX_BYTES = 8 << 20
MAX_TOTAL = 32768


class Budget:
    def __init__(self, cancel):
        self.cancel = cancel
        self.deadline = monotonic()+30
        self.views = VIEWS
        self.requests = VIEWS-1
        self.input = MAX_BYTES
        self.nodes = MAX_TOTAL
        self.images = MAX_FRAME
        self.calls = 12
        self.shapes = MAX_WORDS
        self.glyphs = MAX_GLYPHS

    def check(self):
        if self.cancel.is_set() or monotonic() >= self.deadline:
            raise Denied()


@dataclass(repr=False)
class Window:
    owner: int
    address: str
    session: Session
    authority: Authority
    page: Page
    children: dict = field(default_factory=dict)
    scroll: int = 0
    closed: bool = False
    crypto: SubtleCrypto = field(init=False, repr=False)

    def __post_init__(self):
        self.crypto = SubtleCrypto(self.authority, self.session)

    def close(self):
        if not self.closed:
            self.closed = True
            for child in self.children.values():
                child.close()
            self.children.clear()
            self.crypto.close()
            self.page.close()
            self.authority.close(self.session)

    def seek(self, value, height):
        self.scroll = max(0, min(value, self.page.height-height))

    @property
    def origin(self):
        if self.address.startswith("lumen:"):
            return "lumen:built-in"
        if self.address.startswith("oxbow:"):
            return "oxbow:local"
        if self.address.startswith("oxbow+"):
            return self.address.partition(":")[0]+":"
        return self.session.origin


@dataclass(frozen=True, repr=False)
class Route:
    address: str
    request: Request | None = None
    needs_intent: bool = False


def resolve(site, href):
    """Resolve only within the current URL namespace. Fragments stay local."""
    if (type(href) is not str or not href or not href.isascii()
            or re.search(r"[\x00-\x20\x7f\\]", href)):
        raise Denied()
    if href.startswith("#"):
        return site.address.split("#", 1)[0]+href
    if site.address.startswith("lumen:") and href.startswith("lumen:"):
        if href[6:].split("#", 1)[0] in BUILTIN:
            return href
        raise Denied()
    if site.address.startswith(("lumen:", "oxbow:", "oxbow+")):
        raise Denied()
    address, sep, fragment = urljoin(site.address, href).partition("#")
    target = parse_url(address)
    if target.websocket:
        raise Denied()
    return target.url+sep+fragment


class Loader:
    def __init__(self, wallet, broker=None, *, media=None, servo=None):
        if media is not None and servo is not None:
            raise Denied()
        self.media, self.servo = media, servo
        self.broker = broker or Broker(Authority())
        self._internal = Authority([INTERNAL, PRIVATE])
        self._reader = wallet.project(RO, RO, RO) if wallet.rights & RO == RO else None
        self._folders = {}
        self._serial = count(2)
        # Native dependencies can take minutes to build on a cold checkout.
        # Resolve them once, outside every navigation's wall-clock budget.
        gate()
        worker()
        lumen_style.engine()
        lumen_reflow.engine()
        if self.broker.policy.origins:
            rendezvous.project(rendezvous.Protocol.ORIGIN)

    def attach(self, child):
        """Keep a host-only, immutable binding. History never retargets a slot."""
        if len(self._folders) >= 8:
            raise ValueError("All eight Lumen folder slots are in use")
        key = "oxbow+drop"+str(1+len(self._folders))
        self._folders[key] = child.project(RO, RO, RO)
        return key+":"

    def folder_label(self, text):
        key, sep, _ = text.partition(":")
        return key if sep and key in self._folders else None

    def _file(self, address):
        if address.startswith("oxbow:"):
            if self._reader is None:
                raise Denied()
            return self._reader, relative(address[6:])
        key, sep, suffix = address.partition(":")
        reader = self._folders.get(key)
        if not sep or reader is None:
            raise Denied()
        if not suffix:
            return reader, None
        raw = unquote_to_bytes(suffix)
        if quote_from_bytes(raw) != suffix or relative(raw) != raw:
            raise Denied()
        return reader, raw

    def direct(self, address):
        if not isinstance(address, str) or len(address) > 8192 or any(ord(c) < 32 for c in address):
            raise Denied()
        path, sep, fragment = address.partition("#")
        if path.startswith("lumen:"):
            if path[6:] not in BUILTIN:
                raise Denied()
        elif path.startswith(("oxbow:", "oxbow+")):
            self._file(path)
        else:
            t = parse_url(path)
            if t.websocket or t.origin not in self.broker.policy.origins:
                raise Denied()
            path = t.url
        return Route(path+sep+fragment)

    def follow(self, site, href):
        site.authority.live(site.session)
        url = resolve(site, href)
        if url.startswith("lumen:") or href.startswith("#"):
            return Route(url)
        addr = url.split("#", 1)[0]
        q = self.broker.policy.prepare(site.session, addr, NAVIGATE)
        cross = q.target.origin != site.session.origin
        return Route(url, q, cross and self.broker.policy.declared(q) is None)

    def discard(self, route):
        if route.request is not None:
            self.broker.policy.discard(route.request)

    def _body(self, route, action, check):
        address = route.address.split("#", 1)[0]
        if route.request is not None:
            if (route.request.target.url != address or route.request.operation != NAVIGATE):
                raise Denied()
            session, res = self.broker.navigate(route.request, action=action, check=check)
            return self.broker.policy, session, res.data, res.media, res.frames
        if address.startswith("lumen:"):
            name = address[6:]
            if name not in BUILTIN:
                raise Denied()
            data = (ROOT/(name+".html")).read_bytes()
            return self._internal, self._internal.open(INTERNAL), data, "text/html", frozenset()
        if address.startswith(("oxbow:", "oxbow+")):
            reader, path = self._file(address)
            media = "text/plain"
            if path is None:
                # Render names as literal address text, never active markup.
                # The page cannot dereference the binding on its own.
                from prism_files import listing
                rows = [address+quote_from_bytes(os.fsencode(r["path"])) for r in listing(reader)]
                data = ("Read-only folder\n\n"+"\n".join(rows)).encode("ascii")
            else:
                data = reader.read(path)
                if path.lower().endswith((b".htm", b".html")):
                    media = "text/html"
                if self.media and path.lower().endswith((b".webp", b".obu")):
                    media = "image/webp" if path.lower().endswith(b".webp") else "video/av1"
            return self._internal, self._internal.open(PRIVATE), data, media, frozenset()
        auth = self.broker.policy
        site = auth.open(address)
        try:
            q = auth.prepare(site, address, NAVIGATE, page=False)
            session, res = self.broker.navigate(q, check=check)
            return auth, session, res.data, res.media, res.frames
        finally:
            auth.close(site)

    def load(self, route, width, *, action=None, cancel=None):
        budget = Budget(cancel or Event())
        if budget.cancel.is_set():
            self.discard(route)
            raise Denied()
        auth, session, data, media, frames = self._body(route, action, budget.check)
        return self._window(auth, session, data, media, frames, route.address, width, 1, budget, frozenset())

    def _window(self, auth, session, data, media, frames, address, width, depth, budget, ancestors):
        node = doc = None
        try:
            budget.views -= 1
            budget.input -= len(data)
            budget.check()
            if budget.input < 0 or budget.views < 0 or depth > DEPTH:
                raise Denied()
            if self.servo and media == "text/html":
                # The compatibility guest owns its DOM for one invocation.
                # Only a clipped, inert display list survives.
                page = self.servo.page(data, width)
            else:
                if self.media:
                    doc, images = self.media.page(session.arena, data, media, budget)
                else:
                    doc, images = document(session.arena, data, media), {}
                budget.nodes -= len(doc.head.rows)
                if budget.nodes < 0:
                    raise Denied()
                page = Page(doc, width, images=images, media=self.media, budget=budget)
            node = Window(next(self._serial), address, session, auth, page)
            if "#" in address:
                node.scroll = page.anchor_y(address.split("#", 1)[1])
            ancestors = ancestors | {address.split("#", 1)[0]}
            if depth < DEPTH and auth is self.broker.policy:
                for frame in page.frames:
                    if budget.views == 0 or budget.requests == 0 or budget.input <= 0 or budget.nodes <= 0:
                        break
                    if not frame.url or frame.url.startswith("#"):
                        continue
                    budget.check()
                    try:
                        url = resolve(node, frame.url)
                        target = url.split("#", 1)[0]
                        if target in ancestors or frames is not None and parse_url(target).origin not in frames:
                            continue
                        q = auth.prepare(session, target, FRAME)
                        budget.requests -= 1
                        parents = tuple(parse_url(a).origin for a in ancestors)
                        child, reply = self.broker.navigate(q, check=budget.check, ancestors=parents)
                        node.children[frame.slot] = self._window(auth, child, reply.data, reply.media,
                                                               reply.frames, url, frame.box.w, depth+1, budget, ancestors)
                    except (Denied, Invalid):
                        # An unavailable child is an empty slot. It cannot
                        # redirect or take down the embedding document.
                        continue
            budget.check()
            return node
        except BaseException:
            if node is not None:
                node.close()
            else:
                if doc is not None:
                    doc.close()
                auth.close(session)
            raise


@dataclass(frozen=True)
class Viewport:
    site: Window
    scroll: int
    height: int


class FrameHost:
    """Recompute clipping and input routing in the same Flatland transaction."""
    def __init__(self, root):
        self.root = root

    def scene(self, width, height, pointer=None):
        layers, sites = [], []

        def attach(site, rect, full_height, crop=0, z=1, parent=None):
            site.authority.live(site.session)
            site.page.reflow(rect.w)
            site.seek(site.scroll, full_height)
            offset = site.scroll+crop
            n = len(layers)
            host = sites[parent].site.owner if parent is not None else 1
            layers.append(Layer(site.owner, z, rect.x, rect.y, rect.w, rect.h, host, parent))
            sites.append(Viewport(site, offset, full_height))
            level = 0
            for ph in site.page.frames:
                child = site.children.get(ph.slot)
                if child is None:
                    continue
                b = ph.box
                local = b.y-offset
                top, end = max(0, local), min(local+b.h, rect.h)
                if end > top and b.x < rect.w:
                    level += 1
                    attach(child, Rect(b.x, top, min(b.w, rect.w-b.x), end-top),
                           b.h, top-local, level, n)

        attach(self.root, Rect(0, 0, width, height), height)
        tx = compose(width, height, layers, pointer=pointer)
        return tx, sites

    def pick(self, width, height, x, y):
        if not 0 <= x < width or not 0 <= y < height:
            raise Invalid()
        tx, sites = self.scene(width, height, (x, y))
        p = tx.hit
        if p is None:
            raise Invalid()
        view = sites[p.index]
        return view, view.site.page.href(x-p.x, y-p.y+view.scroll)

    def paint(self, scene, view):
        tx, sites = self.scene(view.w, view.h)
        for p in tx.paint:
            region = sites[p.index]
            area = Rect(view.x+p.x, view.y+p.y, p.width, p.height)
            private = Scene(scene.width, scene.height)
            region.site.page.paint(private, area, region.scroll)
            with private.clip(area.x, area.y, area.w, area.h):
                for ph in region.site.page.frames:
                    if ph.slot in region.site.children:
                        continue
                    y = ph.box.y-region.scroll
                    if y < area.h and y+ph.box.h > 0:
                        private.rect(area.x+ph.box.x, area.y+y, ph.box.w, ph.box.h, "f1f4f7")
                        if ph.box.w > 146 and ph.box.h > 25:
                            private.label(area.x+ph.box.x+10, area.y+y+20, "Frame unavailable",
                                          "5e6a7a", size=13)
            scene.extend(private)
        return tx

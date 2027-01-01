"""Immutable DOM generations and one-shot Vesper render processes."""
from dataclasses import dataclass, field, replace
from functools import lru_cache
import os
import re
import selectors
from struct import Struct
import subprocess
import threading
from time import monotonic

import local_program

HEADER = ROW = Struct("<4Q")
LINKS = Struct("<5Q")
MAX_NODES = 16384
MAX_BYTES = 64 << 20
NAME = re.compile(r"[a-z_][a-z0-9_:.-]{0,127}")


class Invalid(ValueError):
    def __init__(self):
        super().__init__("invalid or stale DOM generation")


@lru_cache(maxsize=1)
def worker():
    return local_program.build("lumen/renderer")


def _exchange(packet, length, *, variable=False):
    # Keep the wall limit independent of the worker's CPU limit. Duplex
    # polling also bounds a reply that starts before the input is consumed.
    path = worker()
    with subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, close_fds=True, cwd="/",
                          env={}, bufsize=0, start_new_session=True) as proc:
        try:
            until = monotonic()+10
            reply = bytearray()
            remaining = memoryview(packet)
            with selectors.DefaultSelector() as poll:
                for stream, event in ((proc.stdin, selectors.EVENT_WRITE),
                                      (proc.stdout, selectors.EVENT_READ)):
                    os.set_blocking(stream.fileno(), False)
                    poll.register(stream, event)
                while poll.get_map():
                    delay = until-monotonic()
                    if delay <= 0:
                        raise Invalid()
                    for key, _ in poll.select(delay):
                        try:
                            if key.fileobj is proc.stdin:
                                n = os.write(key.fd, remaining[:65536])
                                if n <= 0:
                                    raise Invalid()
                                remaining = remaining[n:]
                                if not remaining:
                                    poll.unregister(proc.stdin)
                                    proc.stdin.close()
                            else:
                                block = os.read(key.fd, min(65536, length+1-len(reply)))
                                if not block:
                                    poll.unregister(proc.stdout)
                                    if remaining or (not variable and len(reply) != length):
                                        raise Invalid()
                                reply.extend(block)
                                if len(reply) > length:
                                    raise Invalid()
                        except BlockingIOError:
                            continue
            if proc.wait(timeout=max(0, until-monotonic())):
                raise Invalid()
            return bytes(reply)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise Invalid() from exc
        finally:
            if proc.poll() is None:
                proc.kill()


def render(op, n, a, b, rows, length):
    if (any(type(i) is not int or not 0 < i < 1 << 64 for i in (op, n, a, b, length))
            or n > MAX_NODES or type(rows) not in (bytes, bytearray)):
        raise Invalid()
    if op == 1:
        size, expect = n*ROW.size, n*LINKS.size
    elif op == 2 and a <= 256 and b == 1:
        tiles = (n+15)//16
        size, expect = (tiles*160 + a*4)*8, tiles*a*8
    elif op == 3:
        size, expect = n*8, 8
    else:
        raise Invalid()
    if len(rows) != size or length != expect:
        raise Invalid()
    return _exchange(HEADER.pack(op, n, a, b)+rows, expect)


@dataclass(frozen=True)
class Row:
    parent: int
    tag: str
    attrs: tuple = field(default=(), repr=False)
    text: str = field(default="", repr=False)

    @property
    def kind(self):
        return 2 if self.tag == "#text" else 3 if self.tag == "iframe" else 1

    def attr(self, name, default=""):
        return next((v for k, v in self.attrs if k == name), default)

    def size(self):
        if (type(self.parent) is not int or not 0 <= self.parent <= MAX_NODES
                or type(self.text) is not str or type(self.attrs) is not tuple or len(self.attrs) > 128
                or type(self.tag) is not str or self.kind != 2 and not NAME.fullmatch(self.tag)
                or self.kind == 2 and self.attrs or self.kind != 2 and self.text):
            raise Invalid()
        seen = set()
        size = len(self.tag)+len(self.text.encode())
        for pair in self.attrs:
            if type(pair) is not tuple or len(pair) != 2:
                raise Invalid()
            key, value = pair
            if type(key) is not str or type(value) is not str or not NAME.fullmatch(key) or key in seen:
                raise Invalid()
            seen.add(key)
            size += len(key)+len(value.encode())+16
        return size+ROW.size+LINKS.size


@dataclass(frozen=True)
class Link:
    depth: int
    end: int
    children: int
    following: int
    previous: int


@dataclass(frozen=True)
class NodeId:
    _owner: object = field(repr=False)
    generation: int
    slot: int


@dataclass(frozen=True)
class Snapshot:
    _owner: object = field(repr=False)
    arena: int
    generation: int
    rows: tuple = field(repr=False)
    links: tuple = field(repr=False)

    def ref(self, slot):
        if type(slot) is not int or not 1 <= slot <= len(self.rows):
            raise Invalid()
        return NodeId(self._owner, self.generation, slot)

    def get(self, ref):
        if type(ref) is not NodeId or ref != self.ref(ref.slot):
            raise Invalid()
        return self.rows[ref.slot-1]

    def children(self, ref):
        self.get(ref)
        i = ref.slot+1
        link = self.links[ref.slot-1]
        for _ in range(link.children):
            node = self.ref(i)
            if self.get(node).parent != ref.slot:
                raise Invalid()
            yield node
            i = self.links[i-1].following

    def text(self, ref):
        self.get(ref)
        return "".join(r.text for r in self.rows[ref.slot-1:self.links[ref.slot-1].end])


def index(arena, generation, rows):
    if not 1 <= len(rows) <= MAX_NODES:
        raise Invalid()
    payload = bytearray(len(rows)*ROW.size)
    budget = MAX_BYTES
    for i, row in enumerate(rows):
        if type(row) is not Row:
            raise Invalid()
        budget -= row.size()
        if budget < 0:
            raise Invalid()
        ROW.pack_into(payload, i*ROW.size, arena, generation, row.parent, row.kind)
    response = render(1, len(rows), arena, generation, payload, len(rows)*LINKS.size)
    return tuple(Link(*fields) for fields in LINKS.iter_unpack(response))


class Document:
    """Publish after all validation. An observer always sees one generation."""
    def __init__(self, arena, rows):
        if type(arena) is not int or not 0 < arena < 1 << 64:
            raise Invalid()
        self._lock = threading.RLock()
        rows = tuple(rows)
        self._head = Snapshot(object(), arena, 1, rows, index(arena, 1, rows))

    @property
    def head(self):
        with self._lock:
            if self._head is None:
                raise Invalid()
            return self._head

    def close(self):
        with self._lock:
            self._head = None

    def _publish(self, old, rows):
        generation = old.generation+1
        if generation >= 1 << 64:
            raise Invalid()
        links = index(old.arena, generation, rows)
        with self._lock:
            if old is not self.head:
                raise Invalid()
            self._head = Snapshot(old._owner, old.arena, generation, rows, links)
            return self._head

    def update(self, ref, *, text=None, attrs=None):
        old = self.head
        value = old.get(ref)
        updated = replace(value, text=value.text if text is None else text,
                          attrs=value.attrs if attrs is None else attrs)
        return self._publish(old, old.rows[:ref.slot-1]+(updated,)+old.rows[ref.slot:])

    def splice(self, ref, subtree=()):
        """Replace a subtree. Input parent numbers are local to the replacement."""
        old = self.head
        parent = old.get(ref).parent
        start, end = ref.slot-1, old.links[ref.slot-1].end
        tree = tuple(subtree)
        if (start == 0 and not tree or len(old.rows)+len(tree)-(end-start) > MAX_NODES
                or any(type(row) is not Row or type(row.parent) is not int or
                       not (row.parent == 0 if i == 0 else 1 <= row.parent <= i)
                       for i, row in enumerate(tree))):
            raise Invalid()
        inserted = tuple(replace(r, parent=start+r.parent if r.parent else parent) for r in tree)
        shift = len(tree)-(end-start)
        tail = tuple(replace(r, parent=r.parent+shift) if r.parent > end else r for r in old.rows[end:])
        return self._publish(old, old.rows[:start]+inserted+tail)

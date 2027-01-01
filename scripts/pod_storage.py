"""Local page images and a recoverable shared coordination queue on Oxbow."""
from dataclasses import dataclass
from pathlib import Path
import os
import stat
from struct import Struct
from tempfile import NamedTemporaryFile

from blake3 import blake3

import oxbow
from pod_ledger import Group, Op, STATE
from pod_transport import PAGE
from wallet import Right

HEADER = Struct("<4sQQ32sBB")
ANCHOR = Struct("<QQ32s")
ID = Struct("<Q")
MAX_GROUPS = 8
ZERO = bytes(32)


def digest(data):
    return blake3(data).digest()


def check(condition):
    if not condition:
        raise OSError("invalid or stale pod storage")


def sync(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def require(wallet, need):
    wallet.project(need, need, need)


def private(directory):
    info = directory.lstat()
    check(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077)


def head(directory):
    fd = os.open(directory/"head", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        check(stat.S_ISREG(info.st_mode) and info.st_size == ANCHOR.size)
        data = os.read(fd, ANCHOR.size)
        check(len(data) == ANCHOR.size)
        return ANCHOR.unpack(data)
    finally:
        os.close(fd)


def install(directory, fabric, number, tag):
    with NamedTemporaryFile(dir=directory, delete=False) as f:
        f.write(ANCHOR.pack(fabric, number, tag))
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, directory/"head")
    sync(directory)


@dataclass(frozen=True, slots=True)
class Entry:
    state: Group
    digest: bytes

    def encode(self):
        check(type(self.digest) is bytes and len(self.digest) == 32)
        return self.state.encode()+self.digest

    def live(self, node):
        g = self.state
        if node and node in (g.owner, g.replica):
            yield g.image
        if g.action and node == g.peer:
            # Revocation clears the original action while the provider
            # still holds the window. Pin both possible target versions.
            if g.action != Op.COPY:
                yield g.sequence
            if g.action != Op.MOVE:
                yield g.image


def encode(fabric, number, parent, nodes, entries):
    check(0 < number < 1 << 64 and len(entries) <= MAX_GROUPS)
    return (HEADER.pack(b"NPQ1", fabric, number, parent, len(nodes), len(entries)) +
            b"".join(ID.pack(node) for node in nodes) +
            b"".join(entries[k].encode() for k in sorted(entries)))


def decode(fabric, raw):
    check(len(raw) >= HEADER.size)
    tag, identity, number, parent, count, total = HEADER.unpack_from(raw)
    check(tag == b"NPQ1" and identity == fabric and 2 <= count <= 8 and number
          and total <= MAX_GROUPS and len(raw) == HEADER.size + ID.size*count +
          (STATE.size+32)*total)
    cursor = HEADER.size+ID.size*count
    nodes = tuple(v for v, in ID.iter_unpack(raw[HEADER.size:cursor]))
    check(all(nodes) and len(set((*nodes, fabric))) == count+1)
    entries = {}
    used = 0
    for _ in range(total):
        record = Group.load(raw[cursor:cursor+STATE.size])
        cursor += STATE.size
        check(record.group > max(entries, default=0) and record.fabric == fabric and
              record.nodes == count and not record.mask & used)
        used |= record.mask
        entries[record.group] = Entry(record, raw[cursor:cursor+32])
        cursor += 32
    return number, parent, nodes, entries


def format_pod(directory, wallet, *, nodes=2):
    require(wallet, Right.POD | Right.ADMIN)
    if type(nodes) is not int or not 2 <= nodes <= 8:
        raise ValueError("expected two to eight nodes")
    directory = Path(directory)
    directory.mkdir(mode=0o700)
    private(directory)
    sync(directory.parent)
    disks = tuple(oxbow.format_volume(directory/f"local{i+1}", blocks=512) for i in range(nodes))
    fabric = oxbow.format_volume(directory/"queue", blocks=96)
    with oxbow.Volume(directory/"queue", volume=fabric, background=False) as store:
        initial = encode(fabric, 1, ZERO, disks, {})
        decode(fabric, initial)
        store.write("coord", initial)
        store.checkpoint()
        install(directory, fabric, 1, digest(initial))
    return fabric


def parts(group, image, pages):
    return tuple(f"{group:016x}-{image:016x}-{i}" for i in range((pages+7)//8))


class Queue:
    """One mount owns the software fabric. A page image never enters the queue."""

    def __init__(self, directory, wallet):
        require(wallet, Right.POD)
        self.directory = Path(directory)
        private(self.directory)
        self.store = oxbow.Volume(self.directory/"queue", background=False)
        try:
            self.pid = os.getpid()
            self.fabric = self.store.volume
            self.broken = False
            fabric, acknowledged, expected = head(self.directory)
            check(fabric == self.fabric)
            data = self.store.read("coord")
            self.number, parent, self.nodes, self.entries = decode(fabric, data)
            self.tag = digest(data)
            # The foreground append may have reached stable media just
            # before a crash. Accept only its exact predecessor as anchor.
            if self.number == acknowledged:
                check(expected == self.tag)
            else:
                check(acknowledged+1 == self.number and parent == expected)
                install(self.directory, fabric, self.number, self.tag)
        except BaseException:
            self.store.close()
            raise

    def active(self):
        if self.broken or os.getpid() != self.pid:
            raise RuntimeError("queue requires an exclusive remount")

    def commit(self, row):
        self.active()
        updated = {**self.entries, row.state.group: row}
        raw = encode(self.fabric, self.number+1, self.tag, self.nodes, updated)
        decode(self.fabric, raw)
        self.broken = True
        self.store.write("coord", raw)
        self.store.checkpoint()
        tag = digest(raw)
        install(self.directory, self.fabric, self.number+1, tag)
        self.entries, self.number, self.tag = updated, self.number+1, tag
        self.broken = False

    def used(self):
        return sum(item.state.mask for item in self.entries.values())

    def _local(self, node):
        self.active()
        check(type(node) is int and 1 <= node <= len(self.nodes))
        return oxbow.Volume(self.directory/f"local{node}", volume=self.nodes[node-1],
                            background=False)

    def read(self, row, node, image):
        g = row.state
        with self._local(node) as fs:
            raw = b"".join(fs.read(part) for part in parts(g.group, image, g.pages))
        check(len(raw) == PAGE*g.pages and digest(raw) == row.digest)
        return raw

    def _live(self, node):
        return {part for row in self.entries.values() for number in row.live(node)
                for part in parts(row.state.group, number, row.state.pages)}

    def _collect(self, fs, node):
        live = self._live(node)
        for entry in fs.list():
            if entry.name.decode("ascii") not in live:
                fs.remove(entry.name)

    def collect(self, node):
        with self._local(node) as fs:
            self._collect(fs, node)
            fs.checkpoint()

    def persist(self, row, node, image, pages):
        g = row.state
        check(len(pages) == PAGE*g.pages and digest(pages) == row.digest)
        with self._local(node) as fs:
            self._collect(fs, node)
            for i, name in enumerate(parts(g.group, image, g.pages)):
                block = pages[i*oxbow.MAX_FILE:(i+1)*oxbow.MAX_FILE]
                fs.write(name, block)
            fs.checkpoint()
        # Verify the target's reopen path before issuing a persist receipt.
        check(self.read(row, node, image) == pages)

    def close(self):
        self.broken = True
        self.store.close()

"""File-backed Oxbow. Vesper owns the on-disk format and validates every root."""
from collections import OrderedDict
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import errno
import fcntl
import os
from pathlib import Path
import secrets
import stat
import struct
from threading import RLock

import local_library

BLOCK = 4096
RING = 8
DATA = RING + 2
MAX_FILE = BLOCK * 8
DIR = 8
EXEC = 4
WRITE = 2
READ = 1

EXPORTS = {
    "initialize": ("buffer", "u64", "u64"),
    "checksum": ("bytes",),
    "validate": ("bytes", "u64", "u64"),
    "follows": ("bytes", "bytes"),
    "condense": ("buffer", "bytes"),
    "finish_directory": ("buffer", "bytes", "u64", "u64"),
    "select_changes": ("buffer", "bytes", "u64"),
    "lookup": ("bytes", "u64", "bytes"),
    "put": ("buffer", "u64", "bytes", "u64", "u64", "bytes"),
    "reflink": ("buffer", "u64", "u64", "bytes", "u64"),
    "rename": ("buffer", "u64", "u64", "bytes"),
    "remove": ("buffer", "u64"),
}


def engine():
    return local_library.load("services/oxbow/volume", "oxbow", EXPORTS)


def _check(ok, detail):
    if not ok:
        raise OSError(errno.EIO, detail)


def _slot(generation):
    return 2 + (generation - 2) % RING


@dataclass(frozen=True)
class Entry:
    inode: int
    parent: int
    size: int
    mode: int
    name: bytes
    pages: tuple


def _index(root):
    """Called only after Vesper has checked all offsets, rows and parent links."""
    result = {1: Entry(1, 0, 0, 15, b"", ())}
    for offset in range(128, BLOCK, 128):
        inode, parent, size, mode, length = struct.unpack_from("<QQIBB", root, offset)
        if inode:
            name = root[offset+24:offset+24+length]
            pages = tuple(struct.unpack_from("<II", root, offset+64+8*i)
                          for i in range((size+BLOCK-1)//BLOCK))
            result[inode] = Entry(inode, parent, size, mode, name, pages)
    return result


@dataclass(frozen=True)
class Snapshot:
    generation: int
    data: bytes
    entries: dict
    blocks: frozenset


def _snapshot(number, data):
    entries = _index(data)
    used = frozenset(a for e in entries.values() for a, _ in e.pages)
    return Snapshot(number, data, entries, used)


def _components(path):
    raw = os.fsencode(path)
    if raw in (b"", b"/"):
        return ()
    parts = tuple(raw.removeprefix(b"/").split(b"/"))
    if len(parts) > 31 or any(not part or len(part) > 40 or b"\0" in part or
                              part in (b".", b"..") for part in parts):
        raise ValueError("invalid Oxbow path")
    return parts


def _write(fd, data, lba):
    offset = lba * BLOCK
    while data:
        count = os.pwrite(fd, data, offset)
        _check(count > 0, "short block write")
        offset += count
        data = data[count:]


def format_volume(path, *, blocks=1024, volume=None, core=None):
    """Create exclusively. Never truncate an existing file or open a device."""
    if not 11 <= blocks <= BLOCK:
        raise ValueError("expected 11 to 4096 blocks")
    core = core or engine()
    volume = (secrets.randbits(64) or 1) if volume is None else volume
    root = bytearray(BLOCK)
    if not core.call("initialize", root, volume, blocks):
        raise ValueError("invalid volume identity or size")
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.ftruncate(fd, blocks * BLOCK)
        _write(fd, root, 0)
        os.fsync(fd)
        _write(fd, root, 1)
        os.fsync(fd)
        directory = os.open(Path(path).parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        os.close(fd)
    return volume


class Volume:
    """One exclusive mount. Foreground commits and checkpoints use different slots."""

    def __init__(self, path, *, volume=None, core=None, background=True, observe=None):
        self._core = core or engine()
        self._observe = observe
        self._background = background
        self._lock = RLock()
        self._cache = OrderedDict()
        self._leases = {}
        self._future = None
        self._broken = False
        self._closed = False
        self.fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            info = os.fstat(self.fd)
            _check(stat.S_ISREG(info.st_mode) and info.st_size % BLOCK == 0 and
                   DATA < info.st_size // BLOCK <= BLOCK, "invalid Oxbow image size or file type")
            self.blocks = info.st_size // BLOCK
            self._recover(volume)
            self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="oxbow")
        except BaseException:
            os.close(self.fd)
            raise

    def _read(self, lba):
        _check(0 <= lba < self.blocks, "LBA outside device")
        raw = os.pread(self.fd, BLOCK, lba * BLOCK)
        _check(len(raw) == BLOCK, "truncated block")
        return raw

    def _page(self, lba, expected, cache=True):
        key = (lba, expected)
        if cache and key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        page = self._read(lba)
        _check(self._core.call("checksum", page) == expected, f"bad data checksum at {lba}")
        if cache:
            self._cache[key] = page
            if len(self._cache) > 32:
                self._cache.popitem(last=False)
        return page

    def _candidate(self, lba, expected):
        data = self._read(lba)
        volume, = struct.unpack_from("<Q", data, 8)
        if expected is not None and volume != expected:
            return None
        number = self._core.call("validate", data, volume, self.blocks)
        if not number or lba >= 2 and (number < 2 or _slot(number) != lba):
            return None
        result = _snapshot(number, data)
        for entry in result.entries.values():
            for i, (address, check) in enumerate(entry.pages):
                raw = self._read(address)
                if self._core.call("checksum", raw) != check:
                    return None
                end = entry.size - i * BLOCK
                if end < BLOCK and any(raw[end:]):
                    return None
        return result

    def _recover(self, expected):
        self._roots = {}
        for lba in (0, 1):
            candidate = self._candidate(lba, expected)
            if candidate:
                self._roots[lba] = candidate
        _check(self._roots, "no valid checkpoint for this volume")
        self._checkpoint = max(self._roots, key=lambda n: self._roots[n].generation)
        root = self._roots[self._checkpoint]
        self.volume, = struct.unpack_from("<Q", root.data, 8)
        for cp in self._roots.values():
            _check(cp.data[8:16] == root.data[8:16] and
                   (cp.generation != root.generation or cp.data == root.data),
                   "conflicting checkpoint identities")
        # Walk a contiguous chain from the newest durable checkpoint.
        # Records beyond a gap cannot be resurrected on later appends.
        # A checkpoint with a sound root but damaged data can also
        # become readable again when abandoned blocks are reused.
        self._orphans = {slot for slot in (0, 1) if slot not in self._roots}
        for lba in range(2, DATA):
            record = self._candidate(lba, self.volume)
            if record is not None:
                self._roots[lba] = record
            # A stale record with corrupt data could become valid
            # again if its old pages are reused for identical bytes.
            # Retire it even if the page check above failed.
            if self._core.call("validate", self._read(lba), self.volume, self.blocks) > root.generation:
                self._orphans.add(lba)
        for _ in range(RING):
            lba = _slot(root.generation+1)
            child = self._roots.get(lba)
            if child is None or self._core.call("follows", root.data, child.data) != root.generation+1:
                break
            self._orphans.discard(lba)
            root = child
        self._current = root

    @property
    def generation(self):
        return self._current.generation

    @property
    def checkpoint_generation(self):
        return self._roots[self._checkpoint].generation

    def _open(self):
        if self._closed:
            raise ValueError("closed Oxbow volume")
        _check(not self._broken, "I/O failure, reopen the volume to recover")

    def _resolve(self, parts):
        entry = self._current.entries[1]
        for name in parts:
            if not entry.mode & DIR:
                raise NotADirectoryError(os.fsdecode(entry.name))
            if not entry.mode & EXEC:
                raise PermissionError("directory search denied")
            child = self._core.call("lookup", self._current.data, entry.inode, name)
            if not child:
                raise FileNotFoundError(os.fsdecode(name))
            entry = self._current.entries[child]
        return entry

    def _parent(self, parts):
        if not parts:
            raise PermissionError("cannot replace root")
        parent = self._resolve(parts[:-1])
        if not parent.mode & DIR:
            raise NotADirectoryError(os.fsdecode(parent.name))
        if parent.mode & (WRITE | EXEC) != (WRITE | EXEC):
            raise PermissionError("directory write denied")
        return parent

    @contextmanager
    def pinned(self, path, inode):
        """Use a name only while its original inode is bound at that path."""
        with self._lock:
            if self.stat(path).inode != inode:
                raise OSError(errno.ESTALE, "Oxbow entry was replaced")
            yield

    def stat(self, path):
        with self._lock:
            self._open()
            return self._resolve(_components(path))

    def list(self, path="/"):
        with self._lock:
            root = self.stat(path)
            if not root.mode & DIR:
                raise NotADirectoryError(path)
            if not root.mode & READ:
                raise PermissionError("directory listing denied")
            return sorted((e for e in self._current.entries.values() if e.parent == root.inode),
                          key=lambda e: e.name)

    def read(self, path):
        with self._lock:
            entry = self.stat(path)
            if entry.mode & DIR:
                raise IsADirectoryError(path)
            if not entry.mode & READ:
                raise PermissionError("file read denied")
            return b"".join(self._page(*ref) for ref in entry.pages)[:entry.size]

    def _persist(self, phase, lba, raw):
        _check(len(raw) == BLOCK and 0 <= lba < self.blocks, "invalid block write")
        if self._observe:
            self._observe(phase, lba, raw)
        _write(self.fd, raw, lba)

    def _barrier(self, phase):
        getattr(os, "fdatasync", os.fsync)(self.fd)
        if self._observe:
            self._observe(phase, None, None)

    def _save_snapshot(self, slot, root):
        self._persist("snapshot", slot, root.data)
        self._barrier("snapshot-sync")
        return slot, root

    def _join(self, wait):
        future = self._future
        if future is not None and (wait or future.done()):
            try:
                slot, root = future.result()
            except BaseException:
                self._broken = True
                raise
            self._orphans.discard(slot)
            self._roots[slot] = root
            self._checkpoint = slot
            self._future = None

    def _launch(self):
        if self.generation > self.checkpoint_generation and self._future is None:
            self._future = self._worker.submit(self._save_snapshot, 1-self._checkpoint, self._current)

    def checkpoint(self):
        """Make the current generation readable without its foreground log."""
        with self._lock:
            self._open()
            self._join(True)
            self._launch()
            self._join(True)
            return self.checkpoint_generation

    def _retained(self):
        # Pin everything reachable by either checkpoint and the chain
        # since the older one, including the frozen background snapshot.
        floor = min(root.generation for slot, root in self._roots.items() if slot < 2)
        held = set(self._current.blocks).union(*self._leases.values())
        for slot, root in self._roots.items():
            if slot < 2 or root.generation > floor and slot not in self._orphans:
                held.update(root.blocks)
        return held

    def _commit(self, image, writes=()):
        self._open()
        raw = bytes(image)
        generation = self._core.call("follows", self._current.data, raw)
        _check(generation == self.generation+1, "invalid root transition")
        next_root = _snapshot(generation, raw)
        _check(self._retained().isdisjoint(lba for lba, _ in writes), "would overwrite a live LBA")
        _check(set(lba for lba, _ in writes) == next_root.blocks-self._current.blocks,
               "missing or extra staged pages")
        slot = _slot(generation)
        try:
            self._join(False)
            if generation - self.checkpoint_generation > RING:
                # Never overwrite the oldest log block before a durable
                # checkpoint can replace it during recovery.
                self.checkpoint()
            if self._orphans:
                for obsolete in sorted(self._orphans):
                    self._persist("retire", obsolete, bytes(BLOCK))
                    self._roots.pop(obsolete, None)
                self._barrier("retire-sync")
                self._orphans.clear()
            if writes:
                addresses = {lba for lba, _ in writes}
                for key in tuple(self._cache):
                    if key[0] in addresses:
                        del self._cache[key]
                for address, page in writes:
                    self._persist("data", address, page)
                self._barrier("data-sync")
            self._persist("commit", slot, raw)
            self._barrier("commit-sync")
            self._roots[slot] = next_root
            self._current = next_root
            if self._background and generation - self.checkpoint_generation >= RING//2:
                self._launch()
        except BaseException:
            # Even a reported I/O failure can leave a complete record.
            # Reopen and validate the device before accepting more work.
            self._broken = True
            raise
        return generation

    def _reclaim(self):
        # On a small image both checkpoints may pin old pages. Retain
        # two independent, durable copies of the latest state before
        # releasing the older log. Always write the inactive slot first.
        self.checkpoint()
        alternate = 1-self._checkpoint
        if self._roots.get(alternate) != self._current:
            self._future = self._worker.submit(self._save_snapshot, alternate, self._current)
            self._join(True)

    def _install(self, path, data, mode, *, reclaim=True):
        with self._lock:
            self._open()
            if len(data) > MAX_FILE:
                raise OSError(errno.EFBIG, "Oxbow v1 file exceeds 32 KiB")
            parts = _components(path)
            directory = self._parent(parts)
            old = next((e for e in self._current.entries.values()
                        if e.parent == directory.inode and e.name == parts[-1]), None)
            if old is not None:
                if mode & DIR:
                    raise FileExistsError(path)
                if old.mode & DIR:
                    raise IsADirectoryError(path)
                if not old.mode & WRITE:
                    raise PermissionError("file write denied")
                mode = old.mode
            elif len(self._current.entries) == 32:
                raise OSError(errno.ENOSPC, "no directory slots")
            self._join(False)
            held = self._retained()
            available = (i for i in range(DATA, self.blocks) if i not in held)
            writes = []
            refs = bytearray()
            for i, offset in enumerate(range(0, len(data), BLOCK)):
                page = data[offset:offset+BLOCK].ljust(BLOCK, b"\0")
                if old and i < len(old.pages) and page == self._page(*old.pages[i]):
                    address, digest = old.pages[i]
                else:
                    address = next(available, None)
                    if address is None and reclaim and held != self._current.blocks:
                        self._reclaim()
                        return self._install(path, data, mode, reclaim=False)
                    if address is None:
                        raise OSError(errno.ENOSPC, "no free copy-on-write blocks")
                    digest = self._core.call("checksum", page)
                    writes.append((address, page))
                refs += struct.pack("<II", address, digest)
            image = bytearray(self._current.data)
            if not self._core.call("put", image, directory.inode, parts[-1], mode, len(data), bytes(refs)):
                raise ValueError("volume rejected the proposed directory entry")
            return self._commit(image, writes)

    def write(self, path, data, mode=READ | WRITE):
        if not 1 <= mode <= 7 or not isinstance(data, (bytes, bytearray)):
            raise ValueError("expected bytes and a file permission mask in 1..7")
        return self._install(path, bytes(data), mode)

    def mkdir(self, path, mode=READ | WRITE | EXEC):
        if not 1 <= mode <= 7:
            raise ValueError("expected a directory permission mask in 1..7")
        return self._install(path, b"", mode | DIR)

    def reflink(self, source, target, *, replace=False):
        """Copy immutable page references. A later write diverges per block."""
        with self._lock:
            self._open()
            entry = self.stat(source)
            if entry.mode & DIR:
                raise IsADirectoryError(source)
            if not entry.mode & READ:
                raise PermissionError("source is unreadable")
            dst = _components(target)
            parent = self._parent(dst)
            old = self._core.call("lookup", self._current.data, parent.inode, dst[-1])
            if old:
                if old == entry.inode or not replace:
                    raise FileExistsError(target)
                prior = self._current.entries[old]
                if prior.mode & DIR:
                    raise IsADirectoryError(target)
                if not prior.mode & WRITE:
                    raise PermissionError("target is not writable")
            elif len(self._current.entries) == 32:
                raise OSError(errno.ENOSPC, "no directory slots")
            root = bytearray(self._current.data)
            copied = self._core.call("reflink", root, entry.inode, parent.inode, dst[-1],
                                     int(bool(replace)))
            _check(copied != 0, "volume rejected the clone")
            return self._commit(root)

    def rename(self, source, target):
        with self._lock:
            self._open()
            src, dst = _components(source), _components(target)
            self._parent(src)
            child = self._resolve(src)
            parent = self._parent(dst)
            if self._core.call("lookup", self._current.data, parent.inode, dst[-1]):
                raise FileExistsError(target)
            image = bytearray(self._current.data)
            if not self._core.call("rename", image, child.inode, parent.inode, dst[-1]):
                raise ValueError("invalid move or directory cycle")
            return self._commit(image)

    def remove(self, path):
        with self._lock:
            self._open()
            parts = _components(path)
            self._parent(parts)
            entry = self._resolve(parts)
            image = bytearray(self._current.data)
            if not self._core.call("remove", image, entry.inode):
                raise OSError(errno.ENOTEMPTY, "directory not empty")
            return self._commit(image)

    def close(self):
        with self._lock:
            if not self._closed:
                if self._leases:
                    raise BlockingIOError("settle live Oxbow layers first")
                try:
                    self._join(True)
                finally:
                    self._worker.shutdown(wait=True)
                    self._closed = True
                    os.close(self.fd)

    def __enter__(self):
        self._open()
        return self

    def __exit__(self, *args):
        self.close()

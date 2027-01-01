"""Oxbow semisolates. An open layer only stages private immutable pages."""
from dataclasses import dataclass
import errno
import struct

from oxbow import BLOCK, DATA, Volume, _check, _snapshot
from wallet import Wallet


def _path(root, inode):
    if not inode:
        return None
    parts = []
    while inode != 1:
        entry = root.entries[inode]
        parts.append(entry.name)
        inode = entry.parent
    return b"/".join(reversed(parts))


@dataclass(frozen=True)
class Change:
    slot: int
    action: str
    old: bytes | None
    new: bytes | None
    before: int
    after: int


class Layer(Volume):
    """A private root over a mount or another layer. No device handle."""

    def __init__(self, parent):
        self._parent_mount = parent
        self._lock = parent._lock
        with self._lock:
            parent._open()
            self._core = parent._core
            self.volume = parent.volume
            self.blocks = parent.blocks
            self._base = self._current = parent._current
            self._reserved = frozenset(parent._retained())
            self._staged = {}
            self._leases = {}
            self._closed = False
            self._broken = False
            self._lease = object()
            parent._leases[self._lease] = self._base.blocks

    @property
    def checkpoint_generation(self):
        return self._parent_mount.checkpoint_generation

    def checkpoint(self):
        raise PermissionError("a semisolate cannot checkpoint the device")

    def _join(self, wait):
        # A layer has no checkpoint worker.
        self._open()

    def _reclaim(self):
        self._prune()

    def _prune(self):
        held = self._current.blocks.union(*self._leases.values())
        self._staged = {a: data for a, data in self._staged.items() if a in held}

    def _retained(self):
        return self._reserved.union(self._current.blocks, *self._leases.values())

    def _page(self, lba, expected, cache=True):
        page = self._staged.get(lba)
        if page is None:
            return self._parent_mount._page(lba, expected, cache)
        _check(self._core.call("checksum", page) == expected, "staged checksum mismatch")
        return page

    def _commit(self, image, writes=()):
        self._open()
        raw = bytes(image)
        number = self._core.call("follows", self._current.data, raw)
        _check(number == self.generation+1, "invalid staged edit")
        child = _snapshot(number, raw)
        additions = dict(writes)
        _check(len(additions) == len(writes) and additions.keys() == child.blocks-self._current.blocks,
               "incorrect staged page set")
        _check(self._retained().isdisjoint(additions), "would change a frozen page")
        for address, page in additions.items():
            _check(DATA <= address < self.blocks and len(page) == BLOCK, "invalid staged page")
        self._staged.update(additions)
        self._current = child
        self._prune()
        return number

    def delegate(self, wallet):
        """Rebind a parent's exact wallet, with the same rights and directory."""
        with self._lock:
            self._open()
            cwd = wallet._cwd
            if not cwd:
                return wallet
            if cwd.image is not self._parent_mount:
                raise PermissionError("wallet belongs to another volume or layer")
            with self.pinned(cwd.path, cwd.inode):
                return Wallet.attach(self, cwd.path, wallet.rights)

    def finish_directory(self, path, permissions):
        """Drop creation rights on a directory assembled inside this layer."""
        with self._lock:
            self._top()
            entry = self.stat(path)
            raw = bytearray(self._current.data)
            if not self._core.call("finish_directory", raw, self._base.data, entry.inode, permissions):
                raise PermissionError("only a fresh directory can be narrowed")
            return self._commit(raw)

    def diff(self):
        with self._lock:
            self._open()
            changes = []
            for slot in range(31):
                offset = 128*(slot+1)
                old = self._base.data[offset:offset+128]
                new = self._current.data[offset:offset+128]
                if old == new:
                    continue
                left, = struct.unpack_from("<Q", old)
                right, = struct.unpack_from("<Q", new)
                a, b = _path(self._base, left), _path(self._current, right)
                prior = self._base.entries[left].size if left else 0
                later = self._current.entries[right].size if right else 0
                if not left:
                    action = "create"
                elif not right:
                    action = "remove"
                elif left != right:
                    action = "replace"
                elif a != b:
                    action = "move"
                else:
                    action = "update"
                changes.append(Change(slot, action, a, b, prior, later))
            return changes

    def _top(self):
        self._open()
        if self._leases:
            raise BlockingIOError("settle nested layers first")

    def commit(self, slots=None):
        """Publish one generation. A stale parent remains untouched."""
        with self._lock:
            self._top()
            parent = self._parent_mount
            parent._open()
            if self._base is not parent._current:
                raise OSError(errno.EAGAIN, "semisolate parent changed")
            present = {change.slot for change in self.diff()}
            take = present if slots is None else set(slots)
            if not take <= present:
                raise ValueError("selection contains an unchanged slot")
            if not take:
                self.close()
                return parent.generation
            raw = bytearray(self._base.data)
            if take == present:
                number = self._core.call("condense", raw, self._current.data)
            else:
                mask = sum(1 << index for index in take)
                number = self._core.call("select_changes", raw, self._current.data, mask)
            if number != self._base.generation+1:
                raise ValueError("selection is not a self-contained Oxbow change")
            next_root = _snapshot(number, bytes(raw))
            additions = next_root.blocks - self._base.blocks
            writes = [(address, self._staged[address]) for address in sorted(additions)]
            result = parent._commit(raw, writes)
            self.close()
            return result

    def close(self):
        with self._lock:
            if not self._closed:
                self._top()
                del self._parent_mount._leases[self._lease]
                self._staged.clear()
                self._closed = True
                if isinstance(self._parent_mount, Layer):
                    self._parent_mount._prune()

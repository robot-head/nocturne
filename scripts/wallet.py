"""Host bindings for non-root Oxbow directories and stage-local capabilities."""
from contextlib import contextmanager
from dataclasses import dataclass
from enum import IntFlag
from fnmatch import fnmatchcase
from functools import lru_cache
import os
import errno

import local_library
import oxbow


@dataclass(frozen=True, slots=True)
class FileVersion:
    inode: int
    mode: int
    data: bytes


class Right(IntFlag):
    LOOKUP = 1
    READ = 2
    CREATE = 4
    TRUNCATE = 8
    UNLINK = 16
    NETWORK = 32
    SYSSTAT = 64
    TRACE = 128
    STORE = 256
    ADMIN = 512
    POD = 1024
    KEY = 2048
    GRAFT = 4096
    DEVBOX = 8192


RO = Right.LOOKUP | Right.READ
RW = RO | Right.CREATE | Right.TRUNCATE
DIRECTORY = RW | Right.UNLINK
ALL = Right(16383)


@lru_cache(maxsize=1)
def core():
    return local_library.load("services/wallet", "wallet", {"project": ("u64",)*6,
                                                            "path_depth": ("bytes",)})


def relative(name):
    raw = os.fsencode(name)
    if not core().call("path_depth", raw):
        raise ValueError("expected a nonempty relative Oxbow path")
    return raw.removeprefix(b"./")


@dataclass(frozen=True)
class _Binding:
    image: oxbow.Volume
    path: bytes
    inode: int


@dataclass(frozen=True)
class GrantedEntry:
    name: bytes
    inode: int
    size: int
    mode: int
    _dir: "Wallet"

    def read(self):
        # Bind the grant to the file matched by glob, including when a
        # later rename installs a new file under the same spelling.
        with self._dir._at(self.name, RO) as (volume, path):
            with volume.pinned(path, self.inode):
                return volume.read(path)


@dataclass(frozen=True)
class Wallet:
    rights: Right = Right(0)
    _cwd: _Binding | None = None

    def __post_init__(self):
        if bool(self.rights & DIRECTORY) != (self._cwd is not None):
            raise ValueError("unbound directory rights")
        if self._cwd and self._cwd.inode <= 1:
            raise PermissionError("ambient Oxbow root cannot be delegated")
        self._authorize(self.rights, ALL, 0)

    @classmethod
    def attach(cls, image, path, rights=RO):
        raw = relative(path)
        directory = image.stat(raw)
        if not directory.mode & oxbow.DIR:
            raise NotADirectoryError(os.fsdecode(raw))
        if not directory.mode & oxbow.EXEC or (rights & Right.READ and not directory.mode & oxbow.READ):
            raise PermissionError("directory access denied")
        if rights & (DIRECTORY ^ RO) and not directory.mode & oxbow.WRITE:
            raise PermissionError("directory write denied")
        return cls(rights, _Binding(image, raw, directory.inode))

    def _authorize(self, requested, ceiling, required):
        identity = (self._cwd.image.volume, self._cwd.inode-1) if self._cwd else (0, 0)
        if not core().call("project", *identity, self.rights, requested, ceiling, required):
            raise PermissionError("capability projection denied")

    def project(self, requested, ceiling, required=0):
        self._authorize(requested, ceiling, required)
        return Wallet(Right(requested), self._cwd if requested & DIRECTORY else None)

    def subdir(self, path, requested=RO):
        self._authorize(requested, DIRECTORY, Right.LOOKUP)
        with self._at(path, Right.LOOKUP) as (volume, target):
            return Wallet.attach(volume, target, requested)

    def badge(self):
        directory = "r" if self.rights & Right.READ else ""
        write = self.rights & (Right.CREATE | Right.TRUNCATE)
        if write:
            directory += {Right.CREATE: "c", Right.TRUNCATE: "t"}.get(write, "w")
        if self.rights & Right.UNLINK:
            directory += "u"
        if not directory and self.rights & Right.LOOKUP:
            directory = "lookup"
        fields = ["cwd:" + (directory or "none"),
                  "net:" + ("broker" if self.rights & Right.NETWORK else "none")]
        fields.extend(r.name.lower() for r in Right if r & self.rights and r > Right.NETWORK)
        return "[" + " | ".join(fields) + "]"

    @contextmanager
    def _at(self, path, need, *, here=False):
        self._authorize(self.rights, ALL, need | Right.LOOKUP)
        root = self._cwd
        with root.image.pinned(root.path, root.inode):
            if path is None and not here:
                raise PermissionError("cannot project the granted directory itself")
            suffix = b"" if path is None else b"/" + relative(path)
            yield root.image, root.path + suffix

    def stat(self, path=None):
        with self._at(path, Right.LOOKUP, here=True) as (image, target):
            return image.stat(target)

    def glob(self, pattern=b"*"):
        raw = relative(pattern)
        if b"/" in raw:
            raise ValueError("glob expects a single relative segment")
        with self._at(None, RO, here=True) as (image, target):
            listing = image.list(target)
            reader = self.project(RO, RO, RO)
        for entry in listing:
            if fnmatchcase(entry.name, raw):
                yield GrantedEntry(entry.name, entry.inode, entry.size, entry.mode, reader)

    def read(self, path):
        with self._at(path, RO) as (image, target):
            return image.read(target)

    def read_version(self, path):
        """A value snapshot that carries no directory or file handle."""
        with self._at(path, RO) as (image, target):
            entry = image.stat(target)
            return FileVersion(entry.inode, entry.mode, image.read(target))

    def save(self, path, data, expected):
        """Compare and replace under the directory pin. None means create only."""
        if expected is not None and type(expected) is not FileVersion:
            raise TypeError("expected an Oxbow file version")
        if type(data) is not bytes:
            raise TypeError("expected immutable file contents")
        with self._at(path, RO) as (image, target):
            try:
                entry = image.stat(target)
            except FileNotFoundError:
                current = None
            else:
                current = FileVersion(entry.inode, entry.mode, image.read(target))
            if current != expected:
                raise OSError(errno.ESTALE, "file changed since open")
            mode = current.mode if current else oxbow.READ | oxbow.WRITE
            self._authorize(self.rights, ALL, Right.TRUNCATE if current else Right.CREATE)
            image.write(target, data, mode)
            return FileVersion(image.stat(target).inode, mode, data)

    def write(self, path, data, *, mode=oxbow.READ | oxbow.WRITE):
        with self._at(path, Right.LOOKUP) as (image, target):
            try:
                image.stat(target)
            except FileNotFoundError:
                needed = Right.CREATE
            else:
                needed = Right.TRUNCATE
            self._authorize(self.rights, ALL, needed)
            return image.write(target, data, mode)

    def mkdir(self, name):
        with self._at(name, Right.CREATE) as (image, target):
            return image.mkdir(target)

    def finish_directory(self, name, permissions):
        from semisolate import Layer
        with self._at(name, Right.CREATE) as (image, target):
            if not isinstance(image, Layer):
                raise PermissionError("expected a private layer")
            return image.finish_directory(target, permissions)

    def remove(self, name):
        with self._at(name, Right.UNLINK) as (image, target):
            return image.remove(target)

    def reflink(self, source, destination, target, *, replace=False):
        with self._at(source, RO) as (image, old):
            if not destination._cwd or image is not destination._cwd.image:
                raise ValueError("a reflink requires one volume")
            with destination._at(target, Right.LOOKUP) as (_, new):
                try:
                    image.stat(new)
                except FileNotFoundError:
                    needed = Right.CREATE
                else:
                    needed = Right.TRUNCATE
                destination._authorize(destination.rights, ALL, needed)
                return image.reflink(old, new, replace=replace)

    def move(self, source, destination, target):
        with self._at(source, Right.UNLINK) as (image, old):
            if not destination._cwd or image is not destination._cwd.image:
                raise ValueError("move requires the same volume")
            with destination._at(target, Right.CREATE) as (_, new):
                return image.rename(old, new)

"""Read-only development environments over signed Astral pages.

The lock is supplied by a workspace and selects data only. It never supplies
host commands, native entrypoints, search directories or an activation policy.
"""
from collections import OrderedDict
import json
import os
import stat
from threading import RLock
from time import monotonic_ns
import tomllib
from types import MappingProxyType

from astral_cli import subdirectory
from astral_manifest import (METADATA_LIMIT, PROTECTED, check, fields, load, name, root_bytes,
                             strings, version)
from astral_pager import Pager
from castore import Archive, canonical, encode
from castore_hash import digest


TOOLS = ("vesper", "lean", "logos42", "headers", "prism")
MAX_READ = 1 << 20


def role_entry(role, entry):
    check(role in TOOLS, "unknown toolchain role")
    if role == "headers":
        check(entry.endswith(b".vsys"), "expected a .vsys header")
    else:
        check(entry == b"bin/"+role.encode(), "role and entry disagree")


def package(role, label, release, entry, items, startup=()):
    """Build a self-contained component from an explicit source grant."""
    role_entry(role, canonical(entry))
    return sysroot(label, release, entry, items, startup)


def sysroot(label, release, entry, items, startup=()):
    """Package immutable development inputs with an empty host ceiling."""
    name(label)
    version(release)
    path = canonical(entry)
    check(type(startup) is tuple and all(type(n) is int for n in startup))
    doc = f"""[package]
name = "{label}"
version = "{release}"
edition = "2026"
capability_ceiling = []

[astral]
kind = "sysroot"
entry = {json.dumps(path.decode(), ensure_ascii=False)}
startup = {json.dumps(startup)}
"""
    def inputs():
        files = {}
        for raw, mode, data in items:
            key = canonical(raw)
            check(key not in (b"Loom.toml", b"Loom.lock"), "reserved root path")
            if not mode & 8 and (key == path or key.endswith(PROTECTED)):
                files[key] = digest(data)
            yield key, 13 if mode & 8 else 1, data
        lock = ["format = 1", "", "[files]"]
        for k, h in sorted(files.items()):
            lock.append(f'{json.dumps(k.decode(), ensure_ascii=False)} = "{h.hex()}"')
        yield b"Loom.toml", 1, doc.encode()
        yield b"Loom.lock", 1, ("\n".join(lock)+"\n").encode()

    built = Archive(encode(inputs()))
    load(built)
    return built


def metadata(root, path):
    info = os.stat(path, dir_fd=root, follow_symlinks=False)
    check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= METADATA_LIMIT,
          "expected a bounded regular workspace manifest")
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=root)
    with os.fdopen(fd, "rb") as stream:
        check(os.path.samestat(info, os.fstat(fd)))
        data = stream.read(info.st_size+1)
        check(len(data) == info.st_size and info.st_ctime_ns == os.fstat(fd).st_ctime_ns,
              "manifest changed during open")
        return data


def document(data):
    check(type(data) is bytes and len(data) <= METADATA_LIMIT)
    try:
        return tomllib.loads(data.decode("utf-8"))
    except RecursionError as exc:
        raise ValueError("manifest too deeply nested") from exc


def manifest(raw):
    package = document(raw).get("package")
    check(type(package) is dict and package.get("edition") == "2026")
    name(package.get("name"))
    version(package.get("version"))
    strings(package.get("capability_ceiling"))
    return digest(raw)


def identity(role, pkg):
    item = pkg.manifest
    check(item.kind == "sysroot" and not item.identity.cbom and not item.edges and not item.stubs,
          "expected a sealed zero-ceiling development input")
    role_entry(role, item.entry)
    return dict(name=item.name, version=item.version_text, root=item.root.hex(),
                publisher=pkg.header.key.hex())


def lock(store, raw, pins):
    fields(pins, TOOLS)
    head = manifest(raw)
    output = ["format = 1", "", "[crucible]", f'manifest = "{head.hex()}"']
    names = set()
    for role in TOOLS:
        pin = identity(role, store.package(root_bytes(pins[role])))
        check(pin["name"] not in names, "shadowed component name")
        names.add(pin["name"])
        output.extend(("", "[crucible."+role+"]"))
        output.extend(f'{key} = "{value}"' for key, value in pin.items())
    return ("\n".join(output)+"\n").encode()


class Catalog:
    """One publisher policy lifetime. Warm opens reuse only authenticated indexes."""

    def __init__(self, store):
        self.store = store
        self._indexes = OrderedDict()
        self._last = None

    def _load(self, role, pin):
        fields(pin, ("name", "version", "root", "publisher"))
        key = root_bytes(pin["root"])
        pkg = self._indexes.get(key)
        if pkg is None:
            pkg = self.store.package(key)
        check(pin == identity(role, pkg), "component differs from Loom.lock")
        self._indexes[key] = pkg
        self._indexes.move_to_end(key)
        if len(self._indexes) > 32:
            self._indexes.popitem(last=False)
        return pkg

    def open(self, raw, pinned):
        check(type(raw) is bytes and type(pinned) is bytes)
        # Keep one exact immutable metadata pair for the editor's reopen
        # path. A new store or even a one-byte change forces full validation.
        with self.store._lock:
            self.store.fs._open()
            if self._last and self._last[:2] == (raw, pinned):
                return Environment(self.store, *self._last[2:])
        head = manifest(raw)
        doc = document(pinned)
        fields(doc, ("format", "crucible"))
        check(type(doc["format"]) is int and doc["format"] == 1)
        spec = doc["crucible"]
        fields(spec, ("manifest", *TOOLS))
        check(root_bytes(spec["manifest"]) == head, "stale workspace manifest")
        with self.store._lock:
            self.store.fs._open()
            parts = {k: self._load(k, spec[k]) for k in TOOLS}
            check(len({p.manifest.name for p in parts.values()}) == len(TOOLS))
            tag = digest(pinned).hex()
            self._last = raw, pinned, parts, tag
            return Environment(self.store, parts, tag)

    def workspace(self, directory):
        start = monotonic_ns()
        with subdirectory(directory) as fd:
            ws = self.open(metadata(fd, "Loom.toml"), metadata(fd, "Loom.lock"))
        ws.open_ns = monotonic_ns()-start
        return ws


class Environment:
    """Private page mappings and namespace. No system-profile lookup after pinning."""

    def __init__(self, store, parts, root):
        self.store, self.parts, self.root = store, MappingProxyType(parts), root
        self._pages = OrderedDict()
        self._mutex = RLock()
        self._closed = False
        self.open_ns = 0
        self.transferred = 0

    def _resolve(self, path):
        if self._closed:
            raise ValueError("closed workspace")
        if path == "":
            return None, b"", None
        check(type(path) is str)
        role, _, key = canonical(path).partition(b"/")
        pkg = self.parts.get(role.decode("utf-8"))
        if pkg is None:
            raise FileNotFoundError(path)
        row = pkg.tree.index.entries.get(key)
        if key and row is None:
            raise FileNotFoundError(path)
        return pkg, key, row

    def info(self, path):
        _, _, row = self._resolve(path)
        return (True, 0) if row is None else (row.directory, row.size)

    def entries(self, path):
        pkg, key, row = self._resolve(path)
        if pkg is None:
            return TOOLS
        if row is not None and not row.directory:
            raise NotADirectoryError(path)
        return tuple(k.rpartition(b"/")[2].decode() for k in pkg.tree.index.entries
                     if k.rpartition(b"/")[0] == key)

    def read(self, path, start, length, *, checkpoint=lambda: None):
        with self._mutex:
            pkg, key, row = self._resolve(path)
            if row is None or row.directory:
                raise IsADirectoryError(path)
            check(type(start) is type(length) is int and start >= 0 and 0 <= length <= MAX_READ)
            if start >= row.size or not length:
                return b""
            if path not in self._pages:
                if len(self._pages) == 8:
                    self._pages.popitem(last=False)[1].close()
                self._pages[path] = Pager(self.store, pkg.manifest.root, path=key)
            page = self._pages[path]
            self._pages.move_to_end(path)
            prior = page.transferred
            try:
                return page.read(start, min(length, row.size-start), checkpoint=checkpoint)
            finally:
                self.transferred += page.transferred-prior
                if page.resident >= 16 << 20:
                    self._pages.pop(path).close()

    @property
    def resident(self):
        return sum(page.resident for page in self._pages.values())

    def summary(self):
        return dict(lock=self.root, open_ns=self.open_ns, resident_bytes=self.resident,
                    transferred_pages=self.transferred,
                    components={role: dict(**identity(role, pkg), entry=pkg.manifest.entry.decode(),
                                           bytes=pkg.tree.index.expanded)
                                for role, pkg in self.parts.items()})

    def close(self):
        with self._mutex:
            self._closed = True
            while self._pages:
                self._pages.popitem()[1].close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

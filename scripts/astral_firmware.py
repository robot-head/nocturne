"""Closed, read-only firmware data packages for the AD102 and Apple t8132."""
from dataclasses import dataclass
from functools import lru_cache
import os
import stat
from struct import Struct, pack
import tomllib

from astral_manifest import check, fields, load, read_document, root_bytes, version
from castore import Archive, MAX_READ, encode, merkle, Entry, PAGE
from castore_hash import digest, node
import local_library

ADA = ("gsp_ga10x.bin", "fwsec-frts", "bootloader")
APPLE = ("ans", "agx", "dcp")
FILES = {"ad102": ADA, "t8132": tuple(role+".nfw" for role in APPLE)}
ISA = {"ad102": "x86_64", "t8132": "aarch64"}
DESCRIPTOR = Struct("<4sHHIIQQ32s")
PREFIX = b"firmware/"


@lru_cache(maxsize=1)
def engine():
    return local_library.load("drivers/firmware", "coprocessor", {
        "stage": ("words", "bytes", "bytes", "bytes", "buffer"),
        "descriptor": ("bytes", "u64"),
        "attest": ("bytes", "words", "u64", "bytes"),
    })


def stage(grant, raw, pin, dst):
    # Both Vesper calls borrow the same immutable buffer. Only the
    # digest service can supply a measurement at this boundary.
    check(type(raw) is bytes and 0 < len(raw) <= MAX_READ)
    return engine().call("stage", grant, raw, digest(raw), pin, dst)


def attest(wire, live, raw):
    check(type(raw) is bytes and 0 < len(raw) <= MAX_READ)
    return engine().call("attest", wire, live, len(raw), digest(raw))


def layout(tree, doc, lock):
    """Additional checks during ordinary package admission, before any driver starts."""
    fields(lock, ("format", "firmware", "files"))
    fields(lock["firmware"], ("target", "root"))
    target = lock["firmware"]["target"]
    check(type(target) is str and target in FILES and doc["astral"] == {"kind": "data"}
          and doc["package"]["name"] == "@firmware/"+target
          and doc["package"]["capability_ceiling"] == [] and "dependencies" not in doc,
          "invalid firmware package authority")
    expected = {PREFIX+part.encode() for part in FILES[target]}
    entries = tree.index.entries
    check(entries.keys() == expected | {b"Loom.lock", b"Loom.toml", b"firmware"}
          and all(row.mode == (13 if key == b"firmware" else 1) for key, row in entries.items()),
          "unexpected firmware content or permissions")
    check(tree.index.nodes[b"firmware"] == root_bytes(lock["firmware"]["root"]),
          "unlocked firmware tree")
    check(all(0 < entries[key].size <= MAX_READ for key in expected), "invalid firmware length")
    if target == "t8132":
        check(all(entries[key].size == DESCRIPTOR.size for key in expected))
    return expected


def read(fd, filename, limit=MAX_READ):
    handle = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    try:
        info = os.fstat(handle)
        check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= limit,
              "invalid firmware input")
        with os.fdopen(handle, "rb", closefd=False) as src:
            data = src.read(info.st_size+1)
        check(len(data) == info.st_size and os.fstat(handle).st_ctime_ns == info.st_ctime_ns,
              "changed firmware input")
        return data
    finally:
        os.close(handle)


def observed(fd):
    """Normalize an independently captured, trusted boot handoff and its contents."""
    try:
        boot = tomllib.loads(read(fd, "handoff.toml", 4096).decode())
    except RecursionError:
        raise ValueError("invalid handoff") from None
    fields(boot, ("chip", *APPLE))
    check(type(boot["chip"]) is int and boot["chip"] == 0x8132, "unexpected chip")
    regions = []
    for role, key in enumerate(APPLE, 1):
        item = boot[key]
        fields(item, ("stream", "base"))
        stream, base = item["stream"], item["base"]
        check(type(stream) is int and 0 <= stream <= 255 and type(base) is int and 0 < base < 1 << 48)
        raw = read(fd, key+".bin")
        end = base+len(raw)
        check(all(stop <= base or end <= start for start, stop in regions), "overlapping firmware")
        regions.append((base, end))
        wire = DESCRIPTOR.pack(b"NFW1", 1, role, boot["chip"], stream, base, len(raw), digest(raw))
        check(engine().call("descriptor", wire, role) == DESCRIPTOR.size, "invalid Apple firmware descriptor")
        yield key+".nfw", wire, pack("<4Q", role, stream, base, len(raw)), raw


def build(directory, target, release):
    check(target in FILES)
    version(release)
    if target == "ad102":
        payload = {key: read(directory, key) for key in ADA}
    else:
        payload = {key: wire for key, wire, _, _ in observed(directory)}
    files = {key.encode(): data for key, data in payload.items()}
    entries = {}
    for key, data in sorted(files.items()):
        pages = tuple(node(b"B", data[i:i+PAGE]) for i in range(0, len(data), PAGE))
        entries[key] = Entry(1, len(data), pages)
    root = merkle(entries)[b""].hex()
    doc = f"""[package]
name = "@firmware/{target}"
version = "{release}"
edition = "2026"
capability_ceiling = []

[astral]
kind = "data"
"""
    lock = f"""format = 1

[firmware]
target = "{target}"
root = "{root}"

[files]
"""
    items = [(b"firmware", 13, b""), (b"Loom.toml", 1, doc.encode())]
    for key, data in sorted(files.items()):
        lock += f'"firmware/{key.decode()}" = "{digest(data).hex()}"\n'
        items.append((PREFIX+key, 1, data))
    items.append((b"Loom.lock", 1, lock.encode()))
    archive = Archive(encode(items))
    load(archive).verify_files(archive)
    return archive


@dataclass(frozen=True)
class Window:
    """A read-only DMA range supplied by the launcher, in bytes."""
    domain: int
    pasid: int
    epoch: int
    base: int
    size: int

    def __post_init__(self):
        check(all(type(n) is int and 0 < n < 1 << 64
                  for n in (self.domain, self.pasid, self.epoch, self.base, self.size)))
        check(self.base % PAGE == self.size % PAGE == 0 and self.base+self.size <= 1 << 48,
              "invalid staging aperture")


@dataclass(frozen=True)
class Staged:
    role: str
    iova: int
    size: int
    pages: bytes


class Bundle:
    """Only a separately pinned signed package can reach a driver."""
    def __init__(self, store, pin, target):
        check(target in ISA and store.arch == ISA[target], "incorrect firmware platform")
        self.store = store
        self.package = store.package(root_bytes(pin))
        lock = read_document(self.package.tree, b"Loom.lock")
        check("firmware" in lock and lock["firmware"]["target"] == target,
              "expected a signed firmware package")
        self.target = target
        self.root = lock["firmware"]["root"]

    def _input(self, name):
        from astral_pager import Pager
        path = PREFIX+name.encode()
        with Pager(self.store, self.package.number, path=path) as pager:
            data = pager.read(0, pager.file.size)
        return data, self.package.manifest.files[path]

    def stage(self, window):
        """Verify every AD102 part before releasing any staged pages to the caller."""
        check(self.target == "ad102" and isinstance(window, Window))
        result = []
        base = window.base
        for part in ADA:
            raw, pin = self._input(part)
            size = (len(raw)+PAGE-1) & -PAGE
            check(base+size <= window.base+window.size, "firmware exceeds aperture")
            grant = pack("<5Q", window.domain, window.pasid, window.epoch, base, size)
            dst = bytearray(size)
            check(stage(grant, raw, pin, dst) == size,
                  "rejected firmware or VT-d aperture")
            result.append(Staged(part, base, len(raw), bytes(dst)))
            base += size
        return tuple(result)

    def attest(self, directory):
        """Compare signed descriptors with independent iBoot observations."""
        check(self.target == "t8132")
        result = []
        for key, _, live, raw in observed(directory):
            wire, pin = self._input(key)
            check(digest(wire) == pin and attest(wire, live, raw) == len(raw),
                  "firmware differs from signed Apple carveout")
            _, _, _, _, stream, base, size, _ = DESCRIPTOR.unpack(wire)
            result.append(dict(role=key[:-4], stream=stream, base=base, size=size))
        return tuple(result)

"""Castore Merkle DAG. Archive indexes can be pinned without expanding any leaves."""
from dataclasses import dataclass
from functools import lru_cache
import struct
from types import MappingProxyType
import unicodedata

from castore_hash import node
from lz4page import PAGE, compress, inflate
import local_library

HEADER = struct.Struct("<4sBBHIIQQ32s")
ROW = struct.Struct("<HHIQ")
RECORD = struct.Struct("<HH")
DIR = 8
MAX_EXPANDED = 1 << 32
MAX_INDEX = 128 << 20
MAX_LEAVES = 1 << 20
MAX_READ = 64 << 20


@lru_cache(maxsize=1)
def checker():
    return local_library.load("astral/index", "castore_index", {
        "name": ("bytes",), "inspect": ("bytes",), "record": ("bytes", "u64", "u64"),
    })


def require(condition):
    if not condition:
        raise ValueError("invalid Castore archive or unverified node")


def canonical(path):
    raw = path.encode("utf-8") if isinstance(path, str) else bytes(path)
    require(checker().call("name", raw) and unicodedata.is_normalized("NFC", raw.decode("utf-8")))
    return raw


@dataclass(frozen=True)
class Entry:
    mode: int
    size: int
    leaves: tuple[bytes, ...]

    @property
    def directory(self):
        return bool(self.mode & DIR)

    def page_size(self, index):
        if not 0 <= index < len(self.leaves):
            raise IndexError("page outside file")
        return min(PAGE, self.size-index*PAGE)


def merkle(entries):
    # Paths have already passed the native ordering and segment checks.
    # Reverse byte order visits every descendant before its directory.
    children = {b"": []}
    for path, row in entries.items():
        parent, _, name = path.rpartition(b"/")
        require(parent in children)
        children[parent].append((name, path, row))
        if row.directory:
            children[path] = []
    hashes = {}
    for path, row in entries.items():
        if not row.directory:
            hashes[path] = node(b"F", struct.pack("<Q", row.size) + b"".join(row.leaves))
    for path in reversed(children):
        kids = children[path]
        block = bytearray(struct.pack("<I", len(kids)))
        for name, child, entry in kids:
            block.extend(struct.pack("<HB", len(name), entry.mode))
            block.extend(name)
            block.extend(hashes[child])
        hashes[path] = node(b"D", block)
    return hashes


def page_record(raw):
    require(0 < len(raw) <= PAGE)
    packed = compress(raw)
    if len(packed) < len(raw):
        return RECORD.pack(len(raw), len(packed)) + packed
    return RECORD.pack(len(raw), 0) + bytes(raw)


def verify_page(record, key, n):
    require(record and checker().call("record", record, 0, n) == len(record))
    _, compressed = RECORD.unpack_from(record)
    data = record[RECORD.size:]
    raw = inflate(data, n) if compressed else bytes(data)
    require(node(b"B", raw) == key)
    return raw


def encode(items, *, checkpoint=lambda: None, limit=MAX_EXPANDED):
    """Encode (path, Oxbow mode, bytes) triples. Parents must be explicit."""
    entries, pages = {}, {}
    total = 0
    for path, mode, data in items:
        checkpoint()
        name = canonical(path)
        require(name not in entries and len(entries) < 65535)
        require(0 < mode < 16 and mode & 7 and (not mode & DIR or len(data) == 0))
        total += len(data)
        require(total <= MAX_EXPANDED)
        leaves = []
        for offset in range(0, len(data), PAGE):
            checkpoint()
            block = bytes(data[offset:offset+PAGE])
            key = node(b"B", block)
            leaves.append(key)
            if key not in pages:
                require(len(pages) < MAX_LEAVES)
                pages[key] = page_record(block)
        entries[name] = Entry(mode, len(data), tuple(leaves))
    entries = dict(sorted(entries.items()))
    root = merkle(entries)[b""]
    rows = bytearray()
    for name, row in entries.items():
        rows.extend(ROW.pack(len(name), row.mode, len(row.leaves), row.size))
        rows.extend(name)
        rows.extend(b"".join(row.leaves))
    require(len(rows) <= MAX_INDEX)
    header = HEADER.pack(b"NCA1", 1, 12, 0, len(entries), len(pages), total, len(rows), root)
    index = header + rows
    require(checker().call("inspect", index) == len(index))
    require(len(index) + sum(map(len, pages.values())) <= limit)
    return b"".join([index, *(pages[k] for k in sorted(pages))])


class Index:
    """Immutable metadata. A pin is a 32-byte root from a trusted caller."""

    def __init__(self, src, pin=None):
        end = checker().call("inspect", src)
        require(end)
        self.raw = bytes(src[:end])
        require(len(self.raw) == end and checker().call("inspect", self.raw) == end)
        _, _, _, _, count, unique, self.expanded, _, self.root = HEADER.unpack_from(self.raw)
        require(pin is None or pin == self.root)
        pos, entries, sizes = HEADER.size, {}, {}
        for _ in range(count):
            length, mode, blocks, size = ROW.unpack_from(self.raw, pos)
            pos += ROW.size
            name = canonical(self.raw[pos:pos+length])
            pos += length
            leaves = tuple(self.raw[i:i+32] for i in range(pos, pos+32*blocks, 32))
            pos += 32*blocks
            row = Entry(mode, size, leaves)
            entries[name] = row
            for i, key in enumerate(leaves):
                n = row.page_size(i)
                require(sizes.setdefault(key, n) == n)
        require(len(sizes) == unique and pos == end)
        hashes = merkle(entries)
        require(self.root == hashes[b""])
        self.nodes = MappingProxyType(hashes)
        self.entries = MappingProxyType(entries)
        self.sizes = MappingProxyType(dict(sorted(sizes.items())))


class Tree:
    """Read leaves from an archive, an Oxbow store, or a bounded remote source."""

    def __init__(self, index, read_record):
        self.index = index
        self.record = read_record

    def page(self, key):
        return verify_page(self.record(key), key, self.index.sizes[key])

    def chunks(self, path, *, checkpoint=lambda: None):
        row = self.index.entries[canonical(path)]
        if row.directory:
            raise IsADirectoryError()
        for key in row.leaves:
            checkpoint()
            yield self.page(key)

    def read(self, path, *, checkpoint=lambda: None, limit=MAX_READ):
        name = canonical(path)
        if name not in self.index.entries:
            raise FileNotFoundError()
        require(self.index.entries[name].size <= limit)
        return b"".join(self.chunks(name, checkpoint=checkpoint))

    def verify(self, checkpoint=lambda: None):
        for key in self.index.sizes:
            checkpoint()
            self.page(key)
        return self.index.root


def locate(index, src, start):
    offsets = {}
    pos = start
    for key, n in index.sizes.items():
        size = checker().call("record", src, pos, n)
        require(size)
        offsets[key] = (pos, size)
        pos += size
    require(pos == len(src))
    return MappingProxyType(offsets)


class Archive(Tree):
    def __init__(self, src, pin=None):
        index = Index(src, pin)
        offsets = self.offsets = locate(index, src, len(index.raw))

        def read_record(key):
            start, n = offsets[key]
            return src[start:start+n]

        super().__init__(index, read_record)

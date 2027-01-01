"""Immutable Oxbow extent shards for signed VPKG pages and Merkle blobs."""
from collections import defaultdict
from dataclasses import dataclass
import os
from pathlib import Path
import stat
import struct
from tempfile import TemporaryDirectory

from castore import PAGE, RECORD, checker, page_record
from castore_hash import node
from lz4page import inflate
from oxbow import DATA, READ, Volume, _index, engine, format_volume
from semisolate import Layer

ROWS = 224
SLAB = 8
EXTENT = struct.Struct("<32sHH")
POINTER = struct.Struct("<Q32s")
FANOUT = PAGE//32
MAX_BLOB = 128 << 20


def check(test):
    if not test:
        raise ValueError("inconsistent or damaged Astral shard")


def exact(fd, size, offset):
    data = os.pread(fd, size, offset)
    check(len(data) == size)
    return data


def trusted_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        check(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077)
        return fd
    except BaseException:
        os.close(fd)
        raise


def publish(directory, batch, core):
    # Oxbow headers and checksums remain unmodified. The four record
    # header bytes live in the index, so a literal 4096-byte block takes
    # exactly one physical page and needs no split read.
    rows, pages = bytearray(), []
    for key, record in batch.items():
        size, compressed = RECORD.unpack_from(record)
        rows.extend(EXTENT.pack(key, size, compressed))
        pages.append(record[RECORD.size:].ljust(PAGE, b"\0"))
    fingerprint = node(b"S", rows)
    volume = int.from_bytes(fingerprint[:8], "little") or 1
    target = directory / (fingerprint.hex()+".ox")
    blocks = DATA + (len(rows)+PAGE-1)//PAGE + len(pages)
    with TemporaryDirectory(dir=directory) as scratch:
        path = Path(scratch)/"new"
        format_volume(path, volume=volume, blocks=blocks, core=core)
        with Volume(path, core=core, background=False) as fs, Layer(fs) as layer:
            layer.write(b"index", bytes(rows), READ)
            for i in range(0, len(pages), SLAB):
                layer.write(str(i//SLAB), b"".join(pages[i:i+SLAB]), READ)
            check(layer.commit() == 2)
            check(fs.checkpoint() == 2)
        os.link(path, target, follow_symlinks=False)
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return target


@dataclass(frozen=True)
class Location:
    path: Path
    lba: int
    crc: int
    size: int
    compressed: int

    def read(self, core, data, key):
        check(len(data) == PAGE and core.call("checksum", data) == self.crc)
        end = self.compressed or self.size
        check(not any(data[end:]))
        record = RECORD.pack(self.size, self.compressed)+data[:end]
        check(node(b"R", record) == key)
        return record


def inventory(path, core):
    """Open only the two checkpoint roots and index. No payload scan."""
    check(len(path.stem) == 64 and path.stem.isascii())
    fingerprint = bytes.fromhex(path.stem)
    check(fingerprint.hex() == path.stem)
    volume = int.from_bytes(fingerprint[:8], "little") or 1
    fd = trusted_file(path)
    try:
        size = os.fstat(fd).st_size
        check(size % PAGE == 0 and DATA+2 <= size//PAGE <= DATA+ROWS+2)
        blocks = size//PAGE
        cp = [exact(fd, PAGE, i*PAGE) for i in (0, 1)]
        roots = [r for r in cp if core.call("validate", r, volume, blocks) == 2]
        check(roots and all(r == roots[0] for r in roots))
        entries = {e.name: e for e in _index(roots[0]).values() if e.inode != 1}
        check(all(e.parent == 1 and e.mode == READ for e in entries.values()))
        index = entries.pop(b"index", None)
        check(index and 0 < index.size <= ROWS*EXTENT.size and index.size % EXTENT.size == 0)
        data = bytearray()
        for lba, crc in index.pages:
            raw = exact(fd, PAGE, lba*PAGE)
            check(core.call("checksum", raw) == crc)
            data.extend(raw)
        check(not any(data[index.size:]))
        rows = data[:index.size]
        check(node(b"S", rows) == fingerprint)
        count = len(rows)//EXTENT.size
        pages = []
        for i in range(0, count, SLAB):
            entry = entries.pop(str(i//SLAB).encode(), None)
            check(entry and entry.size == min(SLAB, count-i)*PAGE)
            pages.extend(entry.pages)
        check(not entries and len(pages) == count)
        check(len({a for a, _ in [*pages, *index.pages]}) == blocks-DATA == len(pages)+len(index.pages))
        locations = {}
        for (key, n, packed), (lba, crc) in zip(EXTENT.iter_unpack(rows), pages, strict=True):
            check(key not in locations and 0 < n <= PAGE and packed < n)
            locations[key] = Location(path, lba, crc, n, packed)
        return locations
    finally:
        os.close(fd)


class Shards:
    def __init__(self, directory, core=None):
        self.directory = Path(directory)
        info = self.directory.lstat()
        check(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077)
        self.core = core or engine()
        self.locations = {}
        self.reads = self.pages = 0
        for path in sorted(self.directory.glob("*.ox")):
            self.locations.update(inventory(path, self.core))

    def batch(self):
        return Writer(self)

    def read(self, key):
        return self.collect([key])[key]

    def collect(self, keys, *, transfer=None):
        # Coalesce maximal physically consecutive ranges per shard.
        groups = defaultdict(list)
        for key in dict.fromkeys(keys):
            loc = self.locations.get(key)
            check(loc)
            groups[loc.path].append((loc.lba, key, loc))
        result = {}
        for path, items in groups.items():
            items.sort()
            fd = trusted_file(path)
            try:
                i = 0
                while i < len(items):
                    j = i+1
                    while j < len(items) and items[j][0] == items[j-1][0]+1:
                        j += 1
                    raw = exact(fd, (j-i)*PAGE, items[i][0]*PAGE)
                    if transfer is not None:
                        raw = transfer(raw)
                        check(len(raw) == (j-i)*PAGE)
                    self.reads += 1
                    self.pages += j-i
                    for k in range(i, j):
                        _, key, loc = items[k]
                        result[key] = loc.read(self.core, raw[(k-i)*PAGE:(k-i+1)*PAGE], key)
                    i = j
            finally:
                os.close(fd)
        return result

    def blob(self, pointer):
        check(len(pointer) == POINTER.size)
        size, key = POINTER.unpack(pointer)
        check(0 < size <= MAX_BLOB)
        widths = [(size+PAGE-1)//PAGE]
        while widths[-1] > 1:
            widths.append((widths[-1]+FANOUT-1)//FANOUT)
        keys = [key]
        for width in reversed(widths[:-1]):
            data = self._read_keys(keys, width*32)
            keys = [data[i:i+32] for i in range(0, len(data), 32)]
        return self._read_keys(keys, size)

    def _read_keys(self, keys, size):
        data = bytearray()
        for i in range(0, len(keys), ROWS):
            batch = keys[i:i+ROWS]
            records = self.collect(batch)
            for key in batch:
                record = records[key]
                n, compressed = RECORD.unpack_from(record)
                check(n == min(PAGE, size-len(data)))
                payload = record[RECORD.size:]
                data.extend(inflate(payload, n) if compressed else payload)
        check(len(data) == size)
        return bytes(data)


class Writer:
    def __init__(self, shards):
        self.shards = shards
        self.pending = {}

    def put(self, record):
        check(RECORD.size < len(record) <= PAGE+RECORD.size)
        n, _ = RECORD.unpack_from(record)
        check(checker().call("record", record, 0, n) == len(record))
        key = node(b"R", record)
        if key not in self.shards.locations:
            self.pending[key] = record
            if len(self.pending) == ROWS:
                self.flush()
        return key

    def blob(self, raw):
        size = len(raw)
        check(0 < size <= MAX_BLOB)
        while len(raw) > PAGE:
            raw = b"".join(self.put(page_record(raw[i:i+PAGE])) for i in range(0, len(raw), PAGE))
        return POINTER.pack(size, self.put(page_record(raw)))

    def flush(self):
        if self.pending:
            path = publish(self.shards.directory, self.pending, self.shards.core)
            fresh = inventory(path, self.shards.core)
            check(self.pending.keys() == fresh.keys())
            self.shards.locations.update(fresh)
            self.pending.clear()

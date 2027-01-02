"""In-memory OCI layer projection. Never materialize archive names on the host."""
from collections import deque
from contextlib import closing
from dataclasses import dataclass
import hashlib
import struct

from astral_manifest import check
from castore import canonical
from rv64 import ROOT
from wasm_reactor import Reactor, MAX_INPUT

LAYER = "application/vnd.oci.image.layer.v1.tar"
ENCODINGS = {LAYER: 2, LAYER+"+gzip": 3, LAYER+"+zstd": 4}
MAX_BLOB = 16 << 20
MAX_LAYER = 128 << 20
MAX_NAMES = 32_768
HEADER = struct.Struct("<c4I")


@dataclass(frozen=True)
class Node:
    kind: int
    mode: int
    uid: int
    gid: int
    data: bytes


DIRECTORY = Node(1, 0o755, 0, 0, b"")


def path(value):
    check(len(value) <= 4095)
    while value.startswith(b"./"):
        value = value[2:]
    return canonical(value)


def header(raw):
    check(20 <= len(raw) <= 375)
    kind, length, mode, uid, gid = HEADER.unpack_from(raw)
    pos = HEADER.size
    fields = []
    for bound in (155, 100, 100):
        check(pos < len(raw))
        count = raw[pos]
        pos += 1
        check(count <= bound and pos+count <= len(raw))
        fields.append(raw[pos:pos+count])
        pos += count
    prefix, name, link = fields
    check(pos == len(raw) and name and mode <= 0o777 and length <= MAX_LAYER)
    check(kind in (b"0", b"1", b"2", b"5", b"x", b"L", b"K"))
    check(bool(link) == (kind in (b"1", b"2")))
    check(kind not in (b"1", b"2", b"5") or not length)
    return kind, length, mode, uid, gid, (prefix+b"/" if prefix else b"")+name, link


def pax(payload):
    fields = {}
    at = 0
    while at < len(payload):
        space = payload.find(b" ", at, at+7)
        check(space > at and payload[at:space].isdigit())
        stop = at+int(payload[at:space])
        check(space+3 < stop <= len(payload) and payload[stop-1] == 10)
        key, sep, value = payload[space+1:stop-1].partition(b"=")
        check(key and sep and key not in fields and len(fields) < 128)
        # Never restore ACLs, ambient capabilities, devices or sparse extents.
        check(key in (b"path", b"linkpath", b"mtime", b"atime", b"ctime", b"uname", b"gname",
                      b"comment", b"charset") or key.startswith(b"SCHILY.xattr."))
        fields[key] = value
        at = stop
    return {k: v for k, v in fields.items() if k in (b"path", b"linkpath")}


def entries(raw, dispatch):
    at, pending, count = 0, {}, 0
    while at+512 <= len(raw):
        block = raw[at:at+512]
        at += 512
        if block == bytes(512):
            check(not pending and len(raw) >= at+512 and len(raw) % 512 == 0 and not any(raw[at:]))
            return
        count += 1
        check(count <= MAX_NAMES)
        kind, n, mode, uid, gid, key, target = header(dispatch(6, block))
        check(at+n <= len(raw))
        end = at+((n+511)//512)*512
        check(end <= len(raw) and not any(raw[at+n:end]))
        data = raw[at:at+n]
        at = end
        if kind in (b"x", b"L", b"K"):
            check(n <= 65536)
            if kind == b"x":
                fields = pax(data)
            else:
                check(data.endswith(b"\0"))
                fields = {b"path" if kind == b"L" else b"linkpath": data[:-1]}
            check(not fields.keys() & pending.keys())
            pending.update(fields)
            continue
        key = pending.get(b"path", key)
        target = pending.get(b"linkpath", target)
        pending = {}
        check(bool(target) == (kind in (b"1", b"2")))
        if kind == b"5":
            key = key.rstrip(b"/")
            if key == b".":
                continue
        yield path(key), kind, mode, uid, gid, data, target
    raise ValueError("Incomplete OCI tar layer")


def overlay(lower, members):
    """Whiteouts only mask lower layers, independent of their tar order."""
    upper, links, removed, opaque, names = {}, {}, set(), set(), set()
    for key, kind, mode, uid, gid, data, link in members:
        check(key not in names and not any(part.startswith(b".wh.") for part in key.split(b"/")[:-1]))
        names.add(key)
        parent, _, name = key.rpartition(b"/")
        if name.startswith(b".wh."):
            check(kind == b"0" and not data)
            if name == b".wh..wh..opq":
                opaque.add(parent)
            else:
                removed.add(canonical((parent+b"/" if parent else b"")+name[4:]))
            continue
        if kind == b"1":
            links[key] = path(link)
            continue
        if kind == b"2":
            check(0 < len(link) <= 4095 and b"\0" not in link)
            link.decode("utf-8")
            data = link
        upper[key] = Node({b"0": 0, b"2": 2, b"5": 1}[kind], mode, uid, gid, data)

    hidden = removed | links.keys() | {k for k, v in upper.items() if v.kind != 1}
    result = {}
    for key, item in lower.items():
        if key in hidden:
            continue
        parent = key
        while parent:
            parent = parent.rpartition(b"/")[0]
            if parent in opaque or parent in hidden:
                break
        else:
            result[key] = item
    result.update(upper)
    for key, source in links.items():
        entry = result.get(source)
        check(entry is not None and entry.kind == 0 and source not in links)
        result[key] = entry
    # Every intermediate component must be a real guest directory. A symlink
    # remains literal data, even if an upper layer addresses a child of it.
    for key in names:
        parent = key.rpartition(b"/")[0]
        while parent:
            check(result.setdefault(parent, DIRECTORY).kind == 1)
            check(len(result) <= MAX_NAMES)
            parent = parent.rpartition(b"/")[0]
    check(len(result) <= MAX_NAMES and sum(len(x.data) for x in result.values()) <= MAX_LAYER)
    return result


class Unpacker(Reactor):
    def __init__(self):
        super().__init__((ROOT/"build/aegis-unpack.wasm").read_bytes())

    def apply(self, lower, media, blob, diff, remaining):
        check(type(media) is str and media in ENCODINGS and 0 < len(blob) <= MAX_BLOB)
        requests = deque()

        def commands():
            while requests:
                yield requests.popleft()

        with closing(self.series(commands(), instructions=1 << 33)) as replies:
            def dispatch(op, data=b"x"):
                requests.append((op, data, 0))
                return next(replies).data

            for offset in range(0, len(blob), MAX_INPUT):
                check(dispatch(1, blob[offset:offset+MAX_INPUT]) == b"\x01")
            check(dispatch(ENCODINGS[media]) == b"\x01")
            raw = bytearray()
            while True:
                part = dispatch(5)
                if part == b"\x02":
                    break
                check(1 < len(part) <= 32769 and part[0] == 1)
                check(len(raw)+len(part)-1 <= min(remaining, MAX_LAYER))
                raw.extend(part[1:])
            check(hashlib.sha256(raw).digest() == diff, "wrong uncompressed layer digest")
            return overlay(lower, entries(bytes(raw), dispatch)), len(raw)

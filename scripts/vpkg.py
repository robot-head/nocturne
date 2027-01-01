"""Signed Castore metadata and verifiable compressed records."""
from dataclasses import dataclass
from functools import lru_cache
import struct
from types import MappingProxyType

from cryptography.exceptions import InvalidSignature

from castore import Archive, Index, Tree, locate
from castore_hash import node
import key_service as keys
import local_library

HEADER = struct.Struct("<4sBBHQ")
SIGNED_ROOT = struct.Struct("<8sQ")


@lru_cache(maxsize=1)
def checker():
    return local_library.load("astral/envelope", "vpkg", {
        "signed_end": ("bytes", "bytes"), "index_end": ("bytes",),
    }, ("astral/index", "prism/vault"))


@dataclass(frozen=True)
class Publisher:
    bundle: bytes
    ceiling: int


class Trust:
    """Owner-supplied publishers. A key cannot choose its own ceiling."""
    def __init__(self, publishers):
        supplied = {}
        for publisher in publishers:
            keys.parse_public(publisher.bundle)
            identity = keys.identifier(publisher.bundle)
            if identity in supplied or not 0 <= publisher.ceiling < 1 << 64:
                raise ValueError("invalid or duplicate publisher policy")
            supplied[identity] = publisher
        self._by_key = MappingProxyType(supplied)

    def authorize(self, key):
        if key not in self._by_key:
            raise PermissionError("untrusted publisher")
        return self._by_key[key]


def sign(archive, vault, label, stamp, *, checkpoint=lambda: None):
    # Only permit an already valid, complete logical tree. Bind physical
    # encodings separately so replication can validate without inflation.
    if not isinstance(archive, Archive) or not 0 <= stamp < 1 << 64:
        raise ValueError("invalid signing request")
    archive.verify(checkpoint)
    payload = bytearray(SIGNED_ROOT.pack(b"ASTRAL01", stamp))
    payload.extend(archive.index.raw)
    if len(payload)+32*len(archive.index.sizes) > keys.LIMIT:
        raise ValueError("archive index exceeds signature budget")
    for key in archive.index.sizes:
        checkpoint()
        payload.extend(node(b"R", archive.record(key)))
    signed = vault.run("sign", label, payload)
    return HEADER.pack(b"VPKG", 1, 1, 0, len(signed))+signed


def write(stream, archive, vault, label, stamp):
    stream.write(sign(archive, vault, label, stamp))
    for key in archive.index.sizes:
        stream.write(archive.record(key))


class Envelope:
    """Authenticate an index without opening a data record."""

    def __init__(self, src, trust, pin=None):
        if len(src) < HEADER.size + keys.HEADER.size:
            raise ValueError("truncated package")
        identity = bytes(src[HEADER.size+16:HEADER.size+48])
        self.publisher = trust.authorize(identity)
        end = checker().call("signed_end", src, identity)
        if not end:
            raise ValueError("invalid package signature envelope")
        self.raw = bytes(src[:end])
        if checker().call("signed_end", self.raw, identity) != end:
            raise ValueError("changed package envelope")
        try:
            payload = keys.verified(self.publisher.bundle, self.raw[HEADER.size:])
        except InvalidSignature:
            raise PermissionError("signature verification failed") from None
        offset = checker().call("index_end", payload)
        if not offset:
            raise ValueError("invalid signed metadata")
        self.key = identity
        self.stamp = SIGNED_ROOT.unpack_from(payload)[1]
        self.index = Index(payload[SIGNED_ROOT.size:offset], pin)
        self.records = MappingProxyType(dict(zip(
            self.index.sizes, (payload[i:i+32] for i in range(offset, len(payload), 32)), strict=True,
        )))

    @property
    def root(self):
        return self.index.root

    def bind(self, read):
        def checked(key):
            record = bytes(read(self.records[key]))
            if node(b"R", record) != self.records[key]:
                raise ValueError("unverified compressed page")
            return record
        return Tree(self.index, checked)


class Vpkg:
    def __init__(self, src, trust, pin=None):
        self.header = header = Envelope(src, trust, pin)
        offsets = locate(header.index, src, len(header.raw))
        slots = {header.records[k]: where for k, where in offsets.items()}
        if len(slots) != len(offsets):
            raise ValueError("conflicting record identities")

        def read(key):
            start, n = slots[key]
            return src[start:start+n]

        self.tree = header.bind(read)

"""Astral's portable Vesper hash implementation and domain-separated DAG nodes."""
from functools import lru_cache
import struct

import local_library

PREFIX = b"Nocturne/Castore/v1\0"


@lru_cache(maxsize=1)
def engine():
    return local_library.load("astral/digest", "castore_digest", {"digest": ("bytes", "buffer")},
                              ("build/vesper/packages/vesper-std/hash",))


def digest(raw):
    dst = bytearray(32)
    if engine().call("digest", raw, dst) != 32:
        raise ValueError("hash service failure")
    return bytes(dst)


def node(tag, raw):
    if len(tag) != 1:
        raise ValueError("a DAG node requires a domain byte")
    return digest(PREFIX + tag + struct.pack("<Q", len(raw)) + bytes(raw))

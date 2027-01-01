"""Authenticate and relocate a single private frame before its first mapping."""
from functools import lru_cache
import struct

from castore import PAGE, RECORD, checker
import local_library

ARCH = {"rv64": 1, "aarch64": 2, "x86_64": 3}
RELA = struct.Struct("<QQq")
LAYOUT = struct.Struct("<QQQQ")


@lru_cache(maxsize=1)
def handler():
    return local_library.load("astral/fault", "fault", {
        "materialize": ("bytes", "bytes", "words", "words", "u64", "buffer"),
    }, ("prism/archive", "build/vesper/packages/vesper-std/hash"))


def frame(record, leaf, arch, bias, image_size, page, relocations=b""):
    if len(record) < RECORD.size or len(leaf) != 32 or arch not in ARCH:
        raise ValueError("invalid page request")
    n, _ = RECORD.unpack_from(record)
    if not n or checker().call("record", record, 0, n) != len(record):
        raise ValueError("invalid page record")
    if len(relocations) % RELA.size or len(relocations) > 512*RELA.size:
        raise ValueError("invalid relocation directory")
    layout = LAYOUT.pack(ARCH[arch], bias, image_size, page)
    private = bytearray(PAGE)
    if handler().call("materialize", record[RECORD.size:], leaf, layout, relocations, n, private) != n:
        raise ValueError("rejected leaf or relocation")
    return bytes(private)

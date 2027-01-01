"""Independent raw LZ4 blocks, bounded at the Vesper boundary."""
from functools import lru_cache
import local_library

PAGE = 4096
BOUND = 4128


@lru_cache(maxsize=1)
def codec():
    return local_library.load("prism/archive", "archive",
                              {fn: ("bytes", "buffer") for fn in ("compress", "inflate")})


def compress(raw):
    block = bytearray(BOUND)
    n = codec().call("compress", raw, block)
    if not 0 < n <= BOUND:
        raise ValueError("invalid archive page")
    return bytes(block[:n])


def inflate(block, n):
    if not 0 <= n <= PAGE:
        raise ValueError("invalid page size")
    dst = bytearray(n)
    if codec().call("inflate", block, dst) != n+1:
        raise ValueError("invalid LZ4 block")
    return bytes(dst)

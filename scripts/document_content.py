"""Compare visible bytes and source annotations independently of storage."""
from functools import lru_cache

import local_library


@lru_cache(maxsize=1)
def engine():
    return local_library.load("workspace/content", "content", {
        "same": ("bytes", "bytes"),
        "marked": ("bytes",)*4,
    })


def same(a, b):
    return bool(engine().call("same", a, b))


def marked(a, b, left=b"", right=b""):
    return bool(engine().call("marked", a, b, left, right))

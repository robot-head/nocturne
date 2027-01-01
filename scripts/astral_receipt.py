"""Bound version-two rewrite evidence and fresh Sundance projection checks."""
from functools import lru_cache

import local_library
from local_program import sources
from rv64 import ROOT

MAX_CERT = 128


@lru_cache(maxsize=1)
def engine():
    package = "astral/receipt"
    imported = tuple(f.parent for f in sources(package)
                     if f.name == "Loom.toml" and f.parent != ROOT/package)
    return local_library.load(package, "receipt", {
        "issue": ("buffer",), "admit": ("bytes", "u64", "u64"),
    }, imported)


def issue():
    dst = bytearray(MAX_CERT)
    n = engine().call("issue", dst)
    if not 0 < n <= len(dst):
        raise ValueError("could not encode admission receipt")
    return bytes(dst[:n])


def replay(proof, required, ceiling):
    if engine().call("admit", proof, required, ceiling) != 1:
        raise PermissionError("invalid rewrite chain or unproved authority projection")

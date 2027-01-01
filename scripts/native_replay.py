"""Run a local test package through Vesper's native library verifier.

The stage-2 executable builder declines verified effects (upstream #2918).
The library path emits and verifies machine code, then presents the same
main() -> u64 to the host. Test packages export only this entry point.
"""
from pathlib import Path
import sys
import tempfile

from native import Library
from rv64 import ROOT


def run(package):
    with tempfile.TemporaryDirectory() as work:
        lib = Library(ROOT/package, Path(work), "replay", {"main": ()})
        result = lib.call("main")
        if result != 42:
            raise RuntimeError(f"{package} returned {result}, expected 42")
        print(f"{package} returned 42 through the native library ABI")


if __name__ == "__main__":
    run(sys.argv[1])

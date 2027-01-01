#!/usr/bin/env python3
"""Execute a Nocturne Stage 2 macro with no WASI or ambient imports."""
import argparse
import os
from pathlib import Path
import re
import stat

import wasmtime as w

from isolated import Isolated

FUEL = 10000000
MAX_COMPONENT = 256 << 10


def invoke(component, entry, out, fuel):
    if not 0 < fuel <= FUEL or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", entry):
        raise ValueError("invalid Forge request")
    fd = os.open(component, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_COMPONENT:
            raise ValueError("invalid component")
        data = file.read(MAX_COMPONENT + 1)
        if len(data) != info.st_size or not data.startswith(b"\0asm\x0d\x00\x01\x00"):
            raise ValueError("expected a single Wasm component")
    value = Isolated(data, memory=16 << 20).call(entry.encode("ascii"), fuel)
    if type(value) is not bytes or not 0 < len(value) <= 4096 or not value.isascii():
        raise ValueError("invalid macro reply")
    # The guest never sees a path. The supervisor supplies a fresh directory.
    with (out/"expanded.ves").open("xb") as file:
        file.write(value)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--component", type=Path, required=True)
    parser.add_argument("--entry", required=True)
    parser.add_argument("--fuel", type=int, default=FUEL)
    parser.add_argument("--out", type=Path, required=True)
    try:
        invoke(**vars(parser.parse_args()))
    except (ValueError, OSError, w.WasmtimeError, w.Trap) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

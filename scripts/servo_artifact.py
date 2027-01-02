"""Check a closed Wasm reactor before publishing the local build."""
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

import wasmtime as wasm

from rv64 import ROOT
from wasm_plan import engine, plan, require
from wasm_reactor import interface


def install(path, *, name="lumen-servo.wasm"):
    binary = path.read_bytes()
    module = plan(binary)
    with engine() as host, wasm.Module(host, binary) as compiled:
        require(not interface(compiled))
    out = ROOT/"build"/name
    out.parent.mkdir(exist_ok=True)
    with NamedTemporaryFile(dir=out.parent, delete=False) as f:
        f.write(binary)
    Path(f.name).replace(out)
    print(out.name, module.digest)


if __name__ == "__main__":
    install(Path(sys.argv[1]))

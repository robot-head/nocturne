"""Cache verified native bridges in this checkout's ignored build directory."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import tempfile

from native import Library
from rv64 import ROOT, VESPER


def load(package, name, exports, dependencies=()):
    compiler = shutil.which(VESPER)
    if compiler is None:
        raise FileNotFoundError(f"Cannot find the Vesper compiler {VESPER!r}")
    inputs = [Path(compiler), Path(__file__), Path(__file__).with_name("native.py"),
              ROOT / "tools/vesper.rev"]
    for path in (package, *dependencies):
        base = ROOT / path
        inputs.extend([base / "Loom.toml", *sorted((base / "src").rglob("*.ves")),
                       *sorted((base / "src").rglob("*.vsys"))])
    key = hashlib.sha256(json.dumps([name, exports, platform.machine(), platform.system(),
                                     os.environ.get("CC", "cc")], sort_keys=True).encode())
    for file in inputs:
        key.update(os.fsencode(file))
        with file.open("rb") as src:
            key.update(hashlib.file_digest(src, "sha256").digest())
    directory = ROOT / "build/native"
    directory.mkdir(mode=0o700, exist_ok=True, parents=True)
    shared = directory / f"{name}-{key.hexdigest()}.so"
    if not shared.is_file():
        with tempfile.TemporaryDirectory(dir=directory) as work:
            path = Path(work)
            Library(ROOT / package, path, name, exports, quiet=True)
            # A second compiler process may have won the same race. Each
            # complete image is valid for these exact source and ABI inputs.
            os.replace(path / f"{name}.so", shared)
    return Library.open(shared, name, exports)

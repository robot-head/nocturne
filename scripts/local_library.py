"""Cache verified native bridges in this checkout's ignored build directory."""
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import tempfile

from native import Library
from rv64 import ROOT, VESPER


@lru_cache(maxsize=8)
def _compiler_digest(path, identity):
    with path.open("rb") as src:
        info = os.fstat(src.fileno())
        if _identity(info) != identity:
            raise OSError("compiler changed during fingerprinting")
        digest = hashlib.file_digest(src, "sha256").digest()
        if _identity(os.fstat(src.fileno())) != identity:
            raise OSError("compiler changed during fingerprinting")
        return digest


def _identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def assets(base):
    """Additional inputs to include_str and include_bytes in Loom packages."""
    return sorted(item for item in (base/"data").rglob("*") if item.is_file())


def load(package, name, exports, dependencies=()):
    compiler = shutil.which(VESPER)
    if compiler is None:
        raise FileNotFoundError(f"Cannot find the Vesper compiler {VESPER!r}")
    compiler = Path(compiler)
    inputs = [Path(__file__), Path(__file__).with_name("native.py"),
              ROOT / "tools/vesper.rev"]
    for path in (package, *dependencies):
        base = ROOT / path
        inputs.extend([base / "Loom.toml", *sorted((base / "src").rglob("*.ves")),
                       *sorted((base / "src").rglob("*.vsys")), *assets(base)])
    key = hashlib.sha256(json.dumps([name, exports, platform.machine(), platform.system(),
                                     os.environ.get("CC", "cc")], sort_keys=True).encode())
    # Every bridge depends on the same large executable. Reuse its hash
    # only in this process and while all identity and change fields match.
    key.update(os.fsencode(compiler))
    key.update(_compiler_digest(compiler, _identity(compiler.stat())))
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

"""Build a local Vesper worker with a content key over its Loom dependency closure."""
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import tomllib

from local_library import _compiler_digest, _identity, assets
from rv64 import ROOT, VESPER


def sources(package):
    pending = [(ROOT / package).resolve()]
    visited = set()
    while pending:
        path = pending.pop()
        if path in visited:
            continue
        visited.add(path)
        manifest = path/"Loom.toml"
        doc = tomllib.loads(manifest.read_text())
        yield manifest
        yield from sorted((path/"src").rglob("*.ves"))
        yield from assets(path)
        # Native package objects are compiled by the Vesper driver. Include
        # the selected source and its private headers in the worker identity.
        objects = doc.get("package", {}).get("objects", ())
        if objects:
            for template in objects:
                source = template.replace("@OS@", platform.system().lower())
                yield path/source
            yield from sorted(path.rglob("*.h"))
        # Stage 2 resolves [embed] relative to this manifest. Some compiler
        # preludes live in a sibling package outside its src directory.
        for embedded in doc.get("embed", {}).values():
            yield (path/embedded).resolve()
        for envelope in doc.get("vsys", {}).values():
            yield path/envelope["path"]
        for requirement in doc.get("dependencies", {}).values():
            pending.append((path/requirement["path"]).resolve())


def build(package, *, component=False):
    stage2 = component and os.environ.get("VESPER_STAGE2")
    if stage2:
        from receipt_tools import checked_compiler, stage, upstream
        compiler = checked_compiler(stage2)
        tree = upstream()
    else:
        compiler = shutil.which(VESPER)
    if compiler is None:
        raise FileNotFoundError("Vesper compiler unavailable")
    compiler = Path(compiler)
    target = ["--target", "wasm32-wasip2"] if component else []
    key = hashlib.sha256(b"component" if component else b"worker")
    if stage2:
        key.update(b"direct-stage2\0")
    key.update(_compiler_digest(compiler, _identity(compiler.stat())))
    for text in (str(compiler), platform.system(), platform.machine(), os.environ.get("CC", "cc")):
        key.update(os.fsencode(text)+b"\0")
    for source in (Path(__file__), ROOT/"tools/vesper.rev", *sources(package)):
        key.update(os.fsencode(source)+b"\0")
        key.update(hashlib.sha256(source.read_bytes()).digest())
    directory = ROOT/"build/native"
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    path = directory/f"{Path(package).name}-{key.hexdigest()}"
    if component:
        path = path.with_name(path.name+".wasm")
    if not path.is_file():
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            dst = Path(tmp)/("component.wasm" if component else "worker")
            if stage2:
                relative = (ROOT/package).resolve().relative_to(ROOT)
                stage(ROOT, compiler, relative, dst, upstream_tree=tree)
            else:
                subprocess.run([compiler, "build", ROOT/package, "--simple", *target, "-o", dst],
                               stdout=subprocess.DEVNULL, check=True)
            dst.chmod(0o600 if component else 0o700)
            os.replace(dst, path)
    return path

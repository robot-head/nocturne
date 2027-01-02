"""Build Vesper's source verifier and independent Lean receipt kernel."""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

from calculus import lean_binary
from proof_gate import read_report
from rv64 import ROOT, VESPER

AUDIT = "packages/vesper-verify-source/kernel-audit"
PLAN = "scripts/lean-model-plan.json"
WASMTIME = os.environ.get("WASMTIME_BIN", "wasmtime")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def upstream():
    tree = (ROOT/"build/vesper").resolve(strict=True)
    rev = (ROOT/"tools/vesper.rev").read_text().strip()
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=tree, text=True).strip()
    status = subprocess.check_output(["git", "status", "--porcelain", "--", "lean", PLAN,
                                      "packages"], cwd=tree)
    if actual != rev or status:
        raise ValueError("expected a clean checkout of the pinned Vesper revision")
    return tree


def stage(tree, compiler, package, target, *, upstream_tree=None):
    # The upstream compiler tree can be a symlink outside the WASI preopen.
    extra = ['--dir', f'{upstream_tree}::build/vesper'] if upstream_tree else []
    subprocess.run([WASMTIME, "run", "-C", "cache=n", "-O", "memory-reservation=17179869184",
                    "--env", "VESPER_STAGE2_HEAP_PAGES=262144", "--dir", ".::.", *extra,
                    "--dir", f"{target.parent}::/out", "--argv0", "stage2",
                    compiler, package, "/out/"+target.name, "main"],
                   cwd=tree, check=True, timeout=14400)
    if not target.exists():
        reason = target.with_suffix(".wasm.err.txt")
        raise ValueError(reason.read_text()[:1024] if reason.exists() else "Stage 2 failed")


def checked_compiler(path):
    compiler = Path(path).resolve(strict=True)
    expected = (ROOT/"tools/receipt-stage2.sha256").read_text().strip()
    if sha256(compiler) != expected:
        raise ValueError("Vesper Stage 2 compiler digest mismatch")
    return compiler


def build_exporter(tree, output):
    export = output/"producer.wasm"
    known = os.environ.get("VESPER_STAGE2")
    if known:
        stage(tree, checked_compiler(known), AUDIT, export)
    else:
        compiler = shutil.which(VESPER)
        if not compiler:
            raise FileNotFoundError("Vesper compiler unavailable")
        subprocess.run([Path(compiler).resolve(), "build", tree/AUDIT, "--target", "wasm32-wasip2",
                        "--simple", "-o", export], cwd=tree, check=True, timeout=14400)
    if not export.is_file() or export.stat().st_size == 0:
        raise ValueError("Vesper did not produce the receipt exporter")
    return export


def build_checker(tree, lean, folder):
    version = subprocess.check_output([lean, "--version"], text=True)
    if not version.startswith("Lean (version 4.37.1,"):
        raise ValueError("expected Lean 4.37.1")
    order = read_report((tree/PLAN).read_bytes())["dependencies"]
    for row in order:
        if not row.get("certificate"):
            continue
        name = row["model"]
        dest = folder/(name+".olean")
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([lean, "-j1", "-DwarningAsError=true", "-o", dest, "lean/"+name+".lean"],
                       cwd=tree, env=dict(os.environ, LEAN_PATH=str(folder)),
                       check=True, timeout=1800, stdout=subprocess.DEVNULL)
    if not (folder/"KernelReceiptAudit.olean").is_file():
        raise ValueError("missing receipt kernel audit")


@dataclass(frozen=True)
class Tools:
    tree: Path
    producer: Path
    lean: Path
    checker: Path

    @classmethod
    def build(cls, work):
        work = Path(work).resolve()
        tree = upstream()
        wasm = build_exporter(tree, work)
        binary = work/"producer.cwasm"
        subprocess.run([WASMTIME, "compile", "-C", "cache=n", "-O", "opt-level=0",
                        "-o", binary, wasm], check=True, timeout=1800)
        lean = lean_binary()
        folder = work/"models"
        build_checker(tree, lean, folder)
        return cls(tree, binary, lean, folder)

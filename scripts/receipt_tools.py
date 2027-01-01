"""Build Vesper's source verifier and independent Lean receipt kernel."""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import subprocess

from calculus import lean_binary
from proof_gate import read_report
from rv64 import ROOT

AUDIT = "packages/vesper-verify-source/kernel-audit"
PACKAGE = "packages/vesper-stage2"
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
                                      "packages", "bootstrap/stage2-seed"], cwd=tree)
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
    # Verify a supplied compiler and one rebuilt from the LFS seed identically.
    known = os.environ.get("VESPER_STAGE2")
    if known:
        compiler = known
    else:
        seed = tree/"bootstrap/stage2-seed/stage2.wasm"
        pointer = subprocess.check_output(
            ["git", "show", "HEAD:"+str(seed.relative_to(tree))], cwd=tree, text=True)
        if ("oid sha256:"+sha256(seed)) not in pointer.splitlines():
            raise ValueError("missing or mismatched Vesper Stage 2 LFS seed")
        compiler = output/"second.wasm"
        stage(tree, seed, PACKAGE, output/"first.wasm")
        stage(tree, output/"first.wasm", PACKAGE, compiler)
    compiler = checked_compiler(compiler)
    export = output/"producer.wasm"
    stage(tree, compiler, AUDIT, export)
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

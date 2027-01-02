"""Build Vesper's source verifier and independent Lean receipt kernel."""
from dataclasses import dataclass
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


def upstream():
    tree = (ROOT/"build/vesper").resolve(strict=True)
    rev = (ROOT/"tools/vesper.rev").read_text().strip()
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=tree, text=True).strip()
    status = subprocess.check_output(["git", "status", "--porcelain", "--", "lean", PLAN,
                                      "packages"], cwd=tree)
    if actual != rev or status:
        raise ValueError("expected a clean checkout of the pinned Vesper revision")
    return tree


def build_exporter(tree, output):
    export = output/"producer.wasm"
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

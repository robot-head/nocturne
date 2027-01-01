"""Rebuild and recheck selected codegen model roots from the pinned Vesper tree."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import logos
from proof_closure import Certificate, _setup, check
from proof_gate import file_id, kernel_model, read_report, require
from rv64 import ROOT

ORDER = (
    "VerifiedCodegen", "CodegenComposition", "CodegenValidation", "CodegenControlFlow",
    "CodegenFlowValidation", "CodegenFailScope", "CodegenA64Encoding", "CodegenRv64Encoding",
    "CodegenRv64Semantics", "CodegenX64Encoding", "CodegenCallEncoding", "CodegenFrameImage",
    "CodegenImageBranches", "CodegenImageExit", "CodegenFailureEdges",
)
TARGETS = {
    "VerifiedCodegen": tuple("Vesper.VerifiedCodegen."+s for s in (
        "select_simulates", "select_branch", "select_control")),
    "CodegenRv64Semantics": tuple("Vesper.VerifiedCodegen.Rv64.Sem."+s for s in (
        "row_sim", "row_sim_keeps_header", "compacted_row_sim_keeps_header")),
    "CodegenFailureEdges": tuple("Vesper.CodegenCallEncoding.FailureEdges."+s for s in (
        "checked_failure", "checked_caught_edge", "checked_uncaught_edge",
        "OpenPath.simulates_image", "OpenPath.then_abort")),
}


def compile_one(lean, models, out, module):
    print("Building", module, flush=True)
    subprocess.run([lean, "-j1", "-R", ".", "-o", out/(module+".olean"), module+".lean"],
                   env=dict(os.environ, LEAN_PATH=str(out)), cwd=models,
                   stdout=subprocess.DEVNULL, check=True, timeout=2700)


def audit(lean, models, tool, out, module, controls):
    roots = TARGETS[module]
    native = kernel_model(lean, models, out, module, roots)
    external = check(lean, tool, out, module, roots, models/(module+".lean"), controls)
    require(native.theorems == tuple(sorted(external.roots)))
    return Certificate(native, external)


def verify():
    _, source, tool, lean = logos.configured()
    models = source/"lean"
    subprocess.run(["git", "diff", "--exit-code", "--quiet", "HEAD", "--", "lean", "tools/logos42", "tools/proof-audit"],
                   cwd=source, check=True)
    controls = _setup(source, tool, lean, read_report((tool/"setup-receipt.json").read_bytes()))
    receipts = {}
    files = {m: file_id(models/(m+".lean")) for m in ORDER}
    with TemporaryDirectory() as work:
        out = Path(work)
        for module in ORDER:
            compile_one(lean, models, out, module)
            if module in TARGETS:
                result = audit(lean, models, tool, out, module, controls)
                print("Checked", module, result.closure.checked, flush=True)
                receipts[module] = asdict(result)
        require(files == {m: file_id(models/(m+".lean")) for m in ORDER})
    return dict(revision=(ROOT/"tools/vesper.rev").read_text().strip(), files=files, checks=receipts)


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))

"""Rebuild and recheck selected codegen model roots from the pinned Vesper tree."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import logos
from blake3 import blake3
from proof_closure import Certificate, _setup, check
from proof_gate import AXIOMS, Audit, file_id, read_report, require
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


def kernel_model(lean, models, out, module, roots):
    # The Vesper CLI caps wall-clock time at 300 seconds. Use its exact
    # upstream Lean auditor directly for large codegen dependency graphs.
    auditor = models.parent/"tools/proof-audit/Audit.lean"
    prefix = Path(subprocess.check_output([lean, "--print-prefix"], text=True).strip()).resolve()
    program = file_id(auditor)
    library = (prefix/"lib/lean").resolve()

    def inventory():
        entries = {}
        for f in sorted(out.iterdir()):
            require(f.is_file() and not f.is_symlink() and f.suffix == ".olean")
            entries[f.name] = file_id(f)
        return entries

    files = inventory()
    request = dict(schema_version=1, module=module, root=str(out.resolve()),
                   toolchain_prefix=str(prefix), theorems=sorted(roots), expected_types=[])
    with TemporaryDirectory() as work:
        policy = Path(work)/"request.json"
        policy.write_text(json.dumps(request, sort_keys=True))
        result = subprocess.run([lean, "-j1", "-M8192", "--run", auditor, policy],
                                env=dict(os.environ, LEAN_PATH=""), cwd=work,
                                capture_output=True, check=True, timeout=3600)
    tag = b"VESPER_PROOF_AUDIT_V1:"
    require(result.stdout.startswith(tag) and files == inventory() and program == file_id(auditor))
    report = read_report(result.stdout[len(tag):])
    require(report["schema_version"] == 1 and report["kernel_replayed"] is True)
    n = report["checked_constants"]
    require(type(n) is int and n >= len(roots) > 0)
    modules = set()
    for row in report["modules"]:
        path = Path(row["path"]).resolve(strict=True)
        if not path.is_relative_to(library):
            require(path.parent == out.resolve() and path.name in files)
            require(path.name == row["name"]+".olean")
            modules.add(row["name"])
    require(module in modules)
    names, used = [], set()
    for row in report["theorems"]:
        require(row["type_repr"] and type(row["axioms"]) is list)
        names.append(row["name"])
        used.update(row["axioms"])
    require(sorted(names) == sorted(roots) and used <= AXIOMS)
    digest = blake3(json.dumps(files, sort_keys=True).encode()).hexdigest()
    return Audit(module, digest, n, tuple(sorted(names)), tuple(sorted(used)), program)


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

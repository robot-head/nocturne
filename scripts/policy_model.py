"""Check contracts on the exact, repository-owned Vesper policy program."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from blake3 import blake3
from calculus import lean_binary
from proof_gate import AXIOMS, declarations, read_report, require
from rv64 import ROOT, VESPER

PROGRAM = ROOT/"contracts/policy.ves"
PROOFS = ROOT/"proofs/Policy.lean"
PREFERENCE = {"policy-baseline-v1": 0, "policy-ranked-v1": 1}
BINDINGS = {"main": "entry", "select_mode": "select", "project": "project", "propose": "propose"}
TOTAL = {name: "total" for name in (*BINDINGS, *("ensures_"+k for k in BINDINGS))}
NAMESPACE = "Nocturne.Policy."
CORRECT = {k: NAMESPACE+v+"_correct" for k, v in BINDINGS.items()}
WITNESSES = {k: NAMESPACE+v+"_input" for k, v in BINDINGS.items()}
TERMINATION = NAMESPACE+"terminates"
THEOREMS = (TERMINATION, *(f"VesperVerify.{group}_{i}" for group in ("contract", "precondition")
                           for i in range(len(BINDINGS))))


def source(model):
    require(model in PREFERENCE)
    program = PROGRAM.read_bytes()
    # Instantiate only the closed entry point and its postcondition. Both
    # variants use the same universal choice, projection and handler proofs.
    entry = b"select_mode(1, 2)"
    post = b"result == 1\n}"
    require(program.count(entry) == program.count(post) == 1)
    if PREFERENCE[model] == 0:
        program = program.replace(entry, b"select_mode(0, 2)").replace(post, b"result == 0\n}")
    return program


def verify_report(report, program, proofs, lean):
    require(report["schema"] == "vesper.verify-extract/1" and report["status"] == "kernel_checked")
    require(report["scope"] == "source_lean_extraction")
    require(report["totality"] == TOTAL and report["omitted_executable_definitions"] == [])
    require(report["input_bytes"] == len(program))
    require(report["source_blake3"] == blake3(program).hexdigest())
    require(report["proofs_blake3"] == blake3(proofs).hexdigest())
    require(sorted(report["contracts"]) == sorted(BINDINGS))
    require(report["checked_contracts"] == CORRECT and report["checked_preconditions"] == WITNESSES)
    audit = report["audit"]
    require(report["lean_version"] == audit["lean_version"])
    require(len(audit["artifact_files"]) == 1)
    artifact, = audit["artifact_files"]
    require(artifact["path"] == "VesperExtract.olean" and artifact["bytes"] > 0)
    for value in (artifact["blake3"], report["lean_model_blake3"]):
        require(len(value) == 64 and bytes.fromhex(value).hex() == value)
    return declarations(audit, "VesperExtract", THEOREMS, lean)


def extract(model):
    cli = shutil.which(os.environ.get("VESPER_AUDIT", VESPER))
    if not cli:
        raise FileNotFoundError("missing Vesper audit tool")
    lean = lean_binary()
    program, script = source(model), PROOFS.read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        src, proof = path/"policy.ves", path/"Policy.lean"
        src.write_bytes(program)
        proof.write_bytes(script)
        args = [cli, "verify", src, "--extract", "--proofs", proof, "--theorem", TERMINATION]
        for name, theorem in CORRECT.items():
            args.extend(["--contract-proof", name+"="+theorem,
                         "--contract-witness", name+"="+WITNESSES[name]])
        for axiom in sorted(AXIOMS):
            args.extend(["--allow-axiom", axiom])
        args.extend(["--lean", lean, "--timeout", "300", "--json"])
        p = subprocess.run(args, cwd=ROOT, capture_output=True, check=True, timeout=750,
                           env=dict(os.environ, LEAN_PATH=""))
        report = read_report(p.stdout)
        verify_report(report, program, script, lean)
        return report


def replay(model):
    return declarations(extract(model)["audit"], "VesperExtract", THEOREMS, lean_binary())


if __name__ == "__main__":
    for identifier in PREFERENCE:
        print(json.dumps(dict(model=identifier, **asdict(replay(identifier))), sort_keys=True))

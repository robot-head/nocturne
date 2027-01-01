"""Fresh Lean kernel replay for repository-owned models and a fixed theorem policy."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from blake3 import blake3

from calculus import compile_model, lean_binary
from check_lint import invalid_constant, unique_object
from rv64 import ROOT, VESPER

AXIOMS = frozenset(("propext", "Classical.choice", "Quot.sound"))
ASTRAL = tuple("Astral."+name for name in (
    "certifiedRow", "checkedDependency", "capabilityCeiling", "descends",
    "pathDescends", "acyclic", "demanded", "reachable",
))


def read_report(data):
    return json.loads(data, object_pairs_hook=unique_object, parse_constant=invalid_constant)


def require(ok):
    if not ok:
        raise ValueError("proof replay or theorem policy failed")


def file_id(path):
    return blake3().update_mmap(str(path)).hexdigest() if path.stat().st_size else blake3().hexdigest()


@dataclass(frozen=True)
class Audit:
    module: str
    inventory: str
    constants: int
    theorems: tuple
    axioms: tuple
    auditor: str


def declarations(report, module, names, lean):
    require(report["schema_version"] == 1 and report["module"] == module)
    require(report["status"] == "audited" and report["accepted"] is True)
    require(report["kernel_replayed"] is True and report["cache_eligible"] is False)
    require(report["forbidden_axioms"] == [] and frozenset(report["allowed_axioms"]) == AXIOMS)
    require(report["lean_version"].startswith("Lean (version 4.37.1,"))
    require(report["lean_binary_blake3"] == file_id(lean))
    require(type(report["checked_constants"]) is int and report["checked_constants"] >= len(names) > 0)
    actual, used = [], set()
    for theorem in report["theorems"]:
        actual.append(theorem["name"])
        require(isinstance(theorem["axioms"], list) and theorem["type_repr"])
        used.update(theorem["axioms"])
    require(sorted(actual) == sorted(names) and used <= AXIOMS)
    for key in ("artifact_inventory_blake3", "auditor_blake3"):
        require(len(report[key]) == 64 and bytes.fromhex(report[key]).hex() == report[key])
    return Audit(module, report["artifact_inventory_blake3"], report["checked_constants"],
                 tuple(sorted(actual)), tuple(sorted(used)), report["auditor_blake3"])


def validate(report, root, module, names, lean):
    result = declarations(report, module, names, lean)
    inventory = {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file()}
    require(module.replace(".", "/")+".olean" in inventory)
    for row in report["artifact_files"]:
        path = inventory.pop(row["path"], None)
        require(path and not path.is_symlink() and path.stat().st_size == row["bytes"])
        require(row["blake3"] == file_id(path))
    require(not inventory)
    return result


def replay_artifact(lean, directory, module, names):
    cli = shutil.which(os.environ.get("VESPER_AUDIT", VESPER))
    if not cli:
        raise FileNotFoundError("missing native Vesper proof-audit")
    args = [cli, "proof-audit", module, "--root", directory, "--lean", lean, "--timeout", "300", "--json"]
    for name in names:
        args.extend(["--theorem", name])
    for axiom in sorted(AXIOMS):
        args.extend(["--allow-axiom", axiom])
    result = subprocess.run(args, cwd=ROOT, env=dict(os.environ, LEAN_PATH=""),
                            capture_output=True, check=True, timeout=480)
    return validate(read_report(result.stdout), directory, module, names, lean)


def replay_calculus():
    # Never elaborate code supplied by an archive or a publisher.
    lean = lean_binary()
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory)
        compile_model(lean, path)
        return replay_artifact(lean, path, "Astral", ASTRAL)


if __name__ == "__main__":
    from dataclasses import asdict
    print(json.dumps(asdict(replay_calculus()), sort_keys=True))

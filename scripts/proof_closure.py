"""Recheck local theorem dependency closures in the pinned Logos kernel.

The fixed Vesper adapter keeps its own three targets. This adapter admits no
publisher-selected Lean code or artifacts. Only local callers choose roots.
"""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import logos
from proof_gate import ASTRAL, Audit, file_id, kernel_model, read_report, replay_artifact, require
from rv64 import ROOT

ADAPTER = ROOT/"tools/ProofClosure.lean"
EXPORT = ".lake/build/lib/lean/Export.olean"
KERNEL = ".lake/build/rust/release/logos-kernel"
PRIMITIVES = frozenset((
    "Nat.add", "Nat.sub", "Nat.mul", "Nat.div", "Nat.mod", "Nat.gcd", "Nat.bitwise",
    "Nat.shiftLeft", "Nat.shiftRight", "Char.ofNat", "String.ofList",
))


@dataclass(frozen=True)
class Closure:
    kernel: str
    exporter: str
    adapter: str
    model: str
    artifact: str
    terms: str
    inventory: str
    roots: tuple
    checked: int
    controls: int


@dataclass(frozen=True)
class Certificate:
    audit: Audit
    closure: Closure


def _run(command, *, path="", timeout=300):
    return subprocess.run(command, env=dict(os.environ, LEAN_PATH=path), cwd=ROOT,
                          stdin=subprocess.DEVNULL, capture_output=True,
                          check=True, timeout=timeout).stdout


def _check_rows(base, rows):
    seen = set()
    for row in rows:
        name = row["path"]
        item = base/name
        require(name not in seen and item.is_relative_to(base) and item.resolve(strict=True) == item)
        require(item.is_file() and item.stat().st_size == row["bytes"])
        require(logos.hash_bytes(item) == row["blake3"])
        seen.add(name)
    return seen


def _setup(source, tool, lean, receipt):
    pins = source/"tools/logos42"
    policy = read_report((pins/"pins.json").read_bytes())
    require(policy["profile"] == logos.PROFILE and policy["schema"] == 3)
    for k in ("schema", "profile", "upstream_commit", "exporter_commit", "lean_release",
              "lean_commit", "resource_bundle_blake3", "known_fixes_blake3", "patches",
              "source_manifest_blake3", "checker_relative_path", "kernel_relative_path"):
        require(policy[k] == receipt[k])
    require(receipt["build_exit"] == 0 and receipt["kernel_relative_path"] == KERNEL)
    require(receipt["compiler_path"] == str(lean) and receipt["compiler_blake3"] == logos.hash_bytes(lean))
    require(receipt["pins_blake3"] == logos.hash_bytes(pins/"pins.json"))
    require(receipt["source_manifest"] == read_report((pins/"source-manifest.json").read_bytes())["files"])
    require("Export.lean" in _check_rows(tool, receipt["source_manifest"]))
    names = _check_rows(tool, receipt["build_output_manifest"])
    require({EXPORT, KERNEL} <= names and receipt["kernel_blake3"] == logos.hash_bytes(tool/KERNEL))
    expected = read_report((pins/"controls/cases.json").read_bytes())
    actual = read_report(_run([tool/KERNEL, "--controls", tool/"controls"], timeout=60))
    require(len(expected) == len(actual) == 42)
    for case, row in zip(expected, actual, strict=True):
        require(row["id"] == case["id"] and row["matched"] is True)
        require(row["actual_accept"] is row["expected_accept"] is case["expected_accept"])
        require(row["actual_reason"] == row["expected_reason"] == case["expected_reason"])
    return len(actual)


def _inventory(rows, roots):
    require(0 < len(rows) <= 524288 and 0 < len(roots) == len(set(roots)))
    # Match the structured Lean names. A string component containing a
    # period is distinct from two dotted name components.
    names = {}
    for parts, form in rows:
        require(0 < len(parts) <= 128 and type(form) is int and 0 <= form <= 7)
        key = tuple((tag, text) for tag, text in parts)
        require(all(type(tag) is int and tag in (0, 1) and type(text) is str and text for tag, text in key))
        require(key not in names)
        names[key] = form
    for name in roots:
        require(names.get(tuple((0, part) for part in name.split("."))) == 2)


def check(lean, tool, directory, module, roots, model, controls):
    """Only use with a fresh artifact directory from a trusted local build."""
    artifact = directory/(module+".olean")
    bindings = [tool/KERNEL, tool/EXPORT, ADAPTER, model, artifact]
    hashes = tuple(map(file_id, bindings))
    with TemporaryDirectory() as tmp:
        terms, inventory = Path(tmp)/"terms.ndjson", Path(tmp)/"inventory.json"
        path = os.pathsep.join((str((tool/EXPORT).parent), str(directory)))
        count = _run([lean, "-j1", "-DwarningAsError=true", "--run", ADAPTER,
                      module, terms, inventory, *roots], path=path, timeout=600)
        require(0 < terms.stat().st_size <= 2 << 30 and 0 < inventory.stat().st_size <= 64 << 20)
        rows = read_report(inventory.read_bytes())
        require(count == f"{len(rows)}\n".encode())
        _inventory(rows, roots)
        files = tuple(map(file_id, (terms, inventory)))
        report = read_report(_run([tool/KERNEL, "--check-manifest", terms, inventory], timeout=1800))
        require(report["checked"] == len(rows) and report["declarations"] > 0)
        require(PRIMITIVES <= set(report["validated_primitives"]))
        require(files == tuple(map(file_id, (terms, inventory))) and hashes == tuple(map(file_id, bindings)))
        return Closure(*hashes, *files, tuple(roots), len(rows), controls)


def certify(module, roots, *, source_text=None, large=False):
    """Compile one closed model with Lean, audit the artifact and check its terms."""
    _, source, tool, lean = logos.configured()
    receipt = read_report((tool/"setup-receipt.json").read_bytes())
    controls = _setup(source, tool, lean, receipt)
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        target = base/"out"
        target.mkdir()
        model = base/(module+".lean")
        model.write_bytes((ROOT/"proofs"/model.name).read_bytes() if source_text is None else source_text)
        _run([lean, "-j1", "-DwarningAsError=true", "-R", base, "-o", target/(module+".olean"), model])
        if large:
            subprocess.run(["git", "diff", "--exit-code", "--quiet", "HEAD", "--", "tools/proof-audit"],
                           cwd=source, check=True)
            audit = kernel_model(lean, source/"lean", target, module, roots)
        else:
            audit = replay_artifact(lean, target, module, roots)
        closure = check(lean, tool, target, module, roots, model, controls)
        require(audit.theorems == tuple(sorted(closure.roots)))
        return Certificate(audit, closure)


if __name__ == "__main__":
    from workspace_proof import THEOREMS
    for model, names in (("Astral", ASTRAL), ("Workspace", THEOREMS)):
        print(json.dumps(asdict(certify(model, names)), sort_keys=True), flush=True)

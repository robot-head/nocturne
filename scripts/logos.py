"""Run Vesper's fixed-model Logos checker and bind its coverage to this toolchain."""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import shutil
import signal
from contextlib import suppress
import subprocess
import tempfile

from calculus import lean_binary
from proof_gate import file_id, read_report, require
from rv64 import ROOT

TARGETS = ("rewrite_witness", "arithmetic_oracle", "resource_model42_kernel_snapshot")
SOURCES = ("RewriteWitness.lean", "ArithmeticOracle.lean", "resource/sources/ResourceModel42/Acceptance.lean")
PROFILE = "vesper.logos42/2"
MAX_REPORT = 256 << 10


@dataclass(frozen=True)
class Coverage:
    profile: str
    kernel: str
    declarations: tuple
    roots: tuple
    skipped: tuple
    controls: int


def hash_bytes(path):
    return list(bytes.fromhex(file_id(path)))


def verify_tools(report, source, tool, lean):
    pins = source/"tools/logos42"
    names = read_report((pins/"pins.json").read_bytes())
    setup = read_report((tool/"setup-receipt.json").read_bytes())
    tools = report["tools"]
    require(names["profile"] == PROFILE and setup["schema"] == 3)
    for key in ("profile", "upstream_commit", "exporter_commit", "lean_release", "lean_commit"):
        require(names[key] == tools[key] == setup[key])
    for key in ("source_manifest", "compiler_runtime_manifest", "build_output_manifest",
                "control_inventory", "control_import_manifest"):
        field = key+"_blake3"
        require(len(tools[field]) == 32 and tools[field] == setup[field])
    for key, path in (("pins", pins/"pins.json"), ("known_fixes", pins/"known-fixes.json"),
                      ("compiler", lean), ("checker", tool/".lake/build/bin/logos42"),
                      ("kernel", tool/".lake/build/rust/release/logos-kernel"),
                      ("resource_bundle", pins/"resource-source-manifest.json")):
        field = key+"_blake3"
        require(hash_bytes(path) == tools[field] == setup[field])
    require(hash_bytes(tool/"setup-receipt.json") == tools["receipt_blake3"])
    require(setup["controls"] == report["controls"] and setup["controls_blake3"] == report["controls_blake3"])
    expected = read_report((pins/"controls/cases.json").read_bytes())
    require(len(expected) == len(report["controls"]) == 42)
    for case, row in zip(expected, report["controls"], strict=True):
        require(case["id"] == row["id"] and row["matched"] is True)
        require(case["expected_accept"] is row["expected_accept"] is row["actual_accept"])
        require(case["expected_reason"] == row["expected_reason"] == row["actual_reason"])


def coverage(report, source):
    require(report["schema"] == 3 and report["status"] == "complete")
    require(report["scope"] == "eligible_fresh_closure" and report["tools"]["profile"] == PROFILE)
    require(report["axiom_audit"] == report["implementation_proof_audit"] == "not_run")
    require(report["process_spawns"] > 0)
    for key in ("timeouts", "crashes", "protocol_errors"):
        require(report[key] == 0)
    require(tuple(r["target"] for r in report["targets"]) == TARGETS)
    totals, roots, skipped = [], [], []
    for target, name in zip(report["targets"], SOURCES, strict=True):
        require(target["status"] == "complete" and target["native_compile_exit"] == target["external_exit"] == 0)
        require(target["source"]["path"] == name)
        model = source/"lean"/name.removeprefix("resource/sources/")
        require(target["source"]["bytes"] == model.stat().st_size)
        require(target["source"]["blake3"] == hash_bytes(model))
        inventory, checked = target["inventory"], target["coverage"]
        for key in ("inventory_blake3", "coverage_blake3", "import_manifest_blake3"):
            require(len(bytes(target[key])) == 32)
        require(target["import_files"] > 0 and target["import_bytes"] > 0)
        eligible = inventory["eligibility"]
        require(len(eligible) == 4 and all(type(n) is int and n >= 0 for n in eligible))
        require(sum(eligible) == sum(inventory["forms"]))
        require(eligible[0] == checked["covered"] > 0)
        require(inventory["target_eligibility"][0] == checked["target_covered"] > 0)
        require(checked["required_roots_covered"] == checked["required_roots"] > 0)
        require(checked["skipped"] == eligible[1:])
        for field in ("remaining", "pending", "constructor_pending", "recursor_pending"):
            require(checked[field] == 0)
        totals.append(eligible[0])
        roots.append(checked["required_roots"])
        skipped.append(sum(checked["skipped"]))
    return Coverage(PROFILE, bytes(report["tools"]["kernel_blake3"]).hex(), tuple(totals),
                    tuple(roots), tuple(skipped), len(report["controls"]))


def inventory(report, directory):
    files = {}
    for path in directory.rglob("*"):
        require(not path.is_symlink())
        if path.is_file():
            files[path.relative_to(directory).as_posix()] = path
    listed = {}
    for row in report["artifacts"]:
        name = row["path"]
        path = files.get(name)
        require(name not in listed and path is not None and path.stat().st_size == row["bytes"])
        require(hash_bytes(path) == row["blake3"])
        listed[name] = row
    require(listed)
    roots = {name.split("/")[0] for name in listed}
    require(len(roots) == 1)
    root = roots.pop()+"/"
    require(files.keys() - listed.keys() == {root+"report.json"})
    retained = files[root+"report.json"]
    require(retained.stat().st_size <= MAX_REPORT and read_report(retained.read_bytes()) == report)
    for target in report["targets"]:
        require(target["model_artifacts"])
        for row in (target["source"], *target["model_artifacts"]):
            bound = listed.get(root+row["path"])
            require(bound and row["bytes"] == bound["bytes"] and row["blake3"] == bound["blake3"])


def validate(report, source, tool, lean, directory):
    result = coverage(report, source)
    verify_tools(report, source, tool, lean)
    inventory(report, directory)
    return result


def configured():
    driver = shutil.which(os.environ.get("VESPER_LOGOS42", "logos42"))
    root = os.environ.get("VESPER_LOGOS42_ROOT")
    if not driver or not root:
        raise PermissionError("no trusted external Logos checker")
    source = (ROOT/"build/vesper").resolve(strict=True)
    revision = subprocess.check_output(["git", "-C", source, "rev-parse", "HEAD"], timeout=15)
    require(revision.decode().strip() == (ROOT/"tools/vesper.rev").read_text().strip())
    return Path(driver).resolve(), source, Path(root).resolve(strict=True), lean_binary()


def replay(checkpoint=lambda: None):
    """No archive-supplied arguments, checker, cached verdict, model or Lean code."""
    driver, source, tool, lean = configured()
    with tempfile.TemporaryDirectory() as work:
        directory = Path(work)
        command = [driver, "--tool-root", tool, "--lean", lean, "--artifacts", directory]
        # Keep the fixed checker and its child processes together if the
        # supervisor is cancelled during a long import-closure traversal.
        with subprocess.Popen(command, cwd=source, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, start_new_session=True) as process:
            try:
                for _ in range(3*3600):
                    checkpoint()
                    try:
                        stdout, _ = process.communicate(timeout=1)
                        break
                    except subprocess.TimeoutExpired:
                        pass
                else:
                    raise TimeoutError("external checker exceeded its wall clock limit")
            finally:
                if process.poll() != 0:
                    with suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
            if process.returncode != 0:
                raise PermissionError("Logos did not complete external rechecking")
        require(len(stdout) <= MAX_REPORT)
        return validate(read_report(stdout), source, tool, lean, directory)


if __name__ == "__main__":
    print(json.dumps(asdict(replay()), sort_keys=True))

"""Check the fixed calling conventions between the boards and user tasks."""
import json
import os
import subprocess

from rv64 import ROOT, VESPER, require

BASE = ROOT/"nucleus/abi"


def compare(baseline, candidate):
    tool = os.environ.get("VESPER_SEMVER")
    cmd = [tool] if tool else [VESPER, "semver"]
    result = subprocess.run([*cmd, "--abi", baseline, candidate, "--json"],
                            capture_output=True, timeout=120)
    require(result.returncode in (0, 1) and result.stdout, result.stderr[:500])
    report = json.loads(result.stdout)
    require(report["abi_check"]["evidence"] == "manifests", "missing native ABI evidence")
    if result.returncode:
        require(report["classification"] == "major" and report["issues"],
                "unclassified ABI rejection")
    else:
        require(report["classification"] in ("minor", "patch"), "inconsistent ABI classification")
    return report


def verify(directory, arch, *, quiet=False):
    check_manifests(directory, arch, ("rv64" if arch == "riscv64" else "board", "bootsh", "worker"))
    if not quiet:
        print(f"{arch} board, client and worker export and foreign declarations match 0.1.0")


def check_manifests(directory, arch, names):
    # There is no dynamic linker in the image. Even a compatible addition
    # needs review against the board stubs and the capability manifest.
    for name in names:
        old = BASE/(name+".json")
        new = directory/old.name
        report = compare(old, new)
        count = len(json.loads(old.read_bytes())["functions"])
        require(report["classification"] == "patch" and not report["issues"]
                and not report["required_adapters"]
                and report["abi_check"]["baseline_symbols"] == count
                and report["abi_check"]["candidate_symbols"] == count
                and json.loads(old.read_bytes()) == json.loads(new.read_bytes()),
                f"{arch} {name} ABI drift {str(report)[:640]}")

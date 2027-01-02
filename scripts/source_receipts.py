"""Produce complete source certificates, require a cold and a replay-only
pass, then ask Vesper's independent Lean kernel to check the exact bytes.
"""
import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from blake3 import blake3

from proof_gate import read_report
from receipt_tools import Tools, WASMTIME
from rv64 import ROOT

MAX_MANIFEST = 64 << 20
MAX_RECEIPT = 16 << 20
# Two independent 64-bit input masks need more than the default 4096
# search steps. Complete audit and exact receipt consumption stay on.
SEARCH_BUDGET = 1 << 21
SUBJECTS = {
    "lib": {"clear_sie": 2, "merge_sie": 2, "eligible_pages": 3,
            "clear_members": 3, "restore_pages": 3},
    "dma": {"submission_tail": 2, "loan_offset": 3, "in_progress": 3},
    "mmu": {"level_shift": 2, "bank_a": 1, "bank_b": 2, "vpn_of": 1,
            "vacant_slots": 4, "physical_address": 3},
}
# Narrowing the input domain can make a formerly false theorem provable.
# Review the permitted assumptions separately from the implementation.
ASSUMPTIONS = {
    "level_shift": ("level <= 3",),
    "physical_address": ("pte < 18014398509481984",),
    "loan_offset": ("slot < 16",),
}
# Restrict lifting to one straight-line scalar expression. All the constants
# in these functions are unsigned literals declared at top level.
FUNCTION = re.compile(
    r"^((?:// @verify (?:requires|ensures) [^\n]+\n)+)"
    r"(fn (\w+)\([a-z0-9_: ,]+\) -> (u32|u64)) \{\n"
    r"(    [\w()<> &%|+*^]+)\n\}$", re.M)
CONSTANT = re.compile(r"^const ([A-Z_]+): (u32|u64) = (0x[a-f0-9]+|[0-9]+);$", re.M)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def lift(text, names):
    constants = {key: (width, value) for key, width, value in CONSTANT.findall(text)}
    found = {}
    for headers, signature, name, ty, body in FUNCTION.findall(text):
        require(name in names and name not in found, "unexpected contract")
        clauses = [s.removeprefix("// @verify ") for s in headers.splitlines()]
        premises = tuple(s[9:] for s in clauses if s.startswith("requires "))
        require(premises == ASSUMPTIONS.get(name, ()), "unexpected source preconditions")
        require(sum(s.startswith("ensures ") for s in clauses) == names[name],
                "lost a required postcondition")

        def resolve(match):
            key = match.group()
            require(key in constants and constants[key][0] == ty, "unsupported constant "+key)
            return constants[key][1]

        ordinary = re.sub(r"\b[A-Z_]+\b", resolve, body)
        found[name] = "\n".join((signature, *clauses, "{", ordinary, "}", "")).encode()
    require(found.keys() == names.keys(), "incomplete source contract set")
    return found


def sources():
    for unit, names in SUBJECTS.items():
        text = (ROOT/"nucleus/src"/(unit+".ves")).read_text()
        for name, source in lift(text, names).items():
            yield name, source, names[name]


def read(path, limit):
    with path.open("rb") as f:
        data = f.read(limit+1)
    require(0 < len(data) <= limit, "unexpected certificate size")
    return data


@dataclass(frozen=True)
class Evidence:
    manifest: bytes
    records: bytes

    def claims(self, posts):
        manifest = read_report(self.manifest)
        require(manifest["schema"] == "vesper-kernel-obligations/1", "unknown obligations")
        require(manifest.get("sourceAxioms", []) == [], "trusted declarations forbidden")
        kinds = [req["kind"] for req in manifest["obligations"]]
        require(kinds == ["word-model"]+["word-refutation"]*posts,
                f"unexpected source obligations {kinds}")
        return kinds

    def write(self, path):
        (path/"obligations.json").write_bytes(self.manifest)
        (path/"receipt.bin").write_bytes(self.records)

    @classmethod
    def load(cls, path):
        return cls(read(path/"obligations.json", MAX_MANIFEST),
                   read(path/"receipt.bin", MAX_RECEIPT))


def produce(tools, source, prior=None):
    with TemporaryDirectory() as scratch:
        path = Path(scratch)
        (path/"input.ves").write_bytes(source)
        for filename in ("component.txt", "pins.txt"):
            (path/filename).touch()
        if prior is not None:
            (path/"prior.bin").write_bytes(prior)
        reuse = "true" if prior is not None else "false"
        args = [WASMTIME, "run", "--allow-precompiled", "--dir", scratch+"::.",
                "--invoke", f"main({reuse},{SEARCH_BUDGET},true)", tools.producer]
        result = subprocess.run(args, cwd=tools.tree, capture_output=True, check=True,
                                stdin=subprocess.DEVNULL, timeout=900)
        require(result.stdout.strip() == b"true", "source receipt refused")
        return Evidence.load(path)


def replay(tools, evidence):
    # --echo-accepted binds acceptance to the actual parsed manifest and
    # binary receipt, with no trust pins and no successful empty output.
    with TemporaryDirectory() as scratch:
        path = Path(scratch)
        evidence.write(path)
        request = evidence.manifest + evidence.records
        args = [tools.lean, "-j1", "--run", "lean/KernelReceiptMain.lean", "--echo-accepted",
                str(len(evidence.manifest)), str(len(evidence.records)),
                path/"obligations.json", path/"receipt.bin"]
        result = subprocess.run(args, cwd=tools.tree, capture_output=True,
                                env=dict(os.environ, LEAN_PATH=str(tools.checker)),
                                stdin=subprocess.DEVNULL, timeout=1800)
        require(result.returncode == 0 and result.stdout == request, "independent receipt rejected")


def audit(tools, source, posts, prior=None):
    # Even a supplied stream must regenerate the current requests from
    # the production source. Never use obligations supplied by a package.
    cold = produce(tools, source) if prior is None else prior
    warm = produce(tools, source, cold.records)
    require(warm == cold, "receipt transcript changed during replay")
    warm.claims(posts)
    replay(tools, warm)
    return warm


def check(tools, *, output=None, prior=None):
    if output:
        output.mkdir(mode=0o700)
    report = {}
    for name, source, posts in sources():
        evidence = audit(tools, source, posts, Evidence.load(prior/name) if prior else None)
        if output:
            folder = output/name
            folder.mkdir(mode=0o700)
            evidence.write(folder)
            (folder/"input.ves").write_bytes(source)
        report[name] = dict(source=blake3(source).hexdigest(), claims=evidence.claims(posts),
                            manifest=blake3(evidence.manifest).hexdigest(),
                            stream=blake3(evidence.records).hexdigest())
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--out", type=Path, help="new evidence directory")
    action.add_argument("--replay", type=Path, help="require replay without proof search")
    args = parser.parse_args()
    with TemporaryDirectory() as scratch:
        tools = Tools.build(scratch)
        print(json.dumps(check(tools, output=args.out, prior=args.replay), sort_keys=True))


if __name__ == "__main__":
    main()

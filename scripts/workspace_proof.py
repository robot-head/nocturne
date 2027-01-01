"""Rebuild the workspace model and require a fresh Vesper kernel replay."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from calculus import lean_binary
from proof_gate import replay_artifact
from rv64 import ROOT

THEOREMS = tuple("Workspace."+name for name in (
    "closedUnion", "associative", "commutative", "idempotent", "delivered",
    "convergence", "contiguous", "siblingRuns", "split", "tombstone",
))


def audit():
    lean = lean_binary()
    with TemporaryDirectory() as scratch:
        target = Path(scratch)
        subprocess.run([lean, "-j1", "-DwarningAsError=true", "-R", ROOT/"proofs",
                        "-o", target/"Workspace.olean", ROOT/"proofs/Workspace.lean"],
                       env=dict(os.environ, LEAN_PATH=""), check=True, timeout=120, cwd=ROOT)
        return replay_artifact(lean, target, "Workspace", THEOREMS)


if __name__ == "__main__":
    print(json.dumps(asdict(audit()), sort_keys=True))

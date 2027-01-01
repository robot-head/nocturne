"""Bounded locked dependency graphs. Require agreement with executable Lean."""
from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory

import local_library
from rv64 import ROOT

MAX_KEY = 4096
MAX_EDGES = 65536
MAX_VERSION = 1 << 63
MASK = (1 << 64)-1


@lru_cache(maxsize=1)
def checker():
    return local_library.load("astral/calculus", "calculus", {"solve": ("words", "u64", "word_buffer")})


@dataclass(frozen=True)
class Requirement:
    child: int
    low: int
    high: int
    grant: int


@dataclass(frozen=True)
class Package:
    key: int
    version: int
    mask: int
    dependencies: tuple[Requirement, ...] = ()


def words(packages):
    data = [len(packages)]
    for p in packages:
        data.extend((p.key, p.version, p.mask, len(p.dependencies)))
        for e in p.dependencies:
            data.extend((e.child, e.low, e.high, e.grant))
    return data


def native(policy, graph):
    if not graph or not 0 < graph[0] <= MAX_KEY or len(graph) > 1+4*(MAX_EDGES+graph[0]):
        return 0
    rows = bytearray(graph[0]*32)
    packed = struct.pack(f"<{len(graph)}Q", *graph)
    return checker().call("solve", packed, policy, rows)


def lean_binary():
    path = shutil.which(os.environ.get("VESPER_LEAN", "lean"))
    if not path:
        raise FileNotFoundError("Lean 4.37.1 is required for Astral resolution")
    return Path(path).resolve()


def compile_model(lean, target):
    env = dict(os.environ, LEAN_PATH="")
    version = subprocess.check_output([lean, "--version"], env=env, timeout=30)
    if b"Lean (version 4.37.1," not in version:
        raise ValueError("unexpected Lean toolchain")
    subprocess.run([lean, "-R", ROOT/"proofs", "-o", target/"Astral.olean",
                    ROOT/"proofs/Astral.lean"], env=env, check=True, capture_output=True,
                   timeout=120, cwd=ROOT)


def lean_batch(cases):
    """Elaborate only repository-owned source. Candidates supply decimal data."""
    lean = lean_binary()
    payload = "".join(" ".join(map(str, (policy, *g)))+"\n" for policy, g in cases)
    with TemporaryDirectory() as scratch:
        path = Path(scratch)
        compile_model(lean, path)
        env = dict(os.environ, LEAN_PATH=scratch)
        result = subprocess.run([lean, "--run", ROOT/"tools/Resolve.lean"], input=payload.encode(),
                                capture_output=True, timeout=180, env=env, cwd=ROOT, check=True)
    keys = result.stdout.splitlines()
    if len(keys) != len(cases) or any(not k.isdigit() for k in keys):
        raise ValueError("invalid Lean resolution")
    return [int(k) for k in keys]


def resolve(policy, packages):
    """Return the root slot only after both implementations accept."""
    if not 0 <= policy <= MASK or not 0 < len(packages) <= MAX_KEY:
        raise ValueError("invalid policy or package count")
    if sum(len(p.dependencies) for p in packages) > MAX_EDGES:
        raise ValueError("too many dependencies")
    graph = words(packages)
    if any(not 0 <= n <= MASK for n in graph):
        raise ValueError("invalid locked value")
    verdict = native(policy, graph)
    if not verdict or verdict != packages[-1].key+1 or lean_batch([(policy, graph)]) != [verdict]:
        raise ValueError("inconsistent, unreachable or unauthorized package")
    return verdict-1

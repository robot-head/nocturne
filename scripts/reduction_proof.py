"""Specialize the repository's row reduction model with checked numeric constants."""
from dataclasses import asdict

from prism_schema import CliDiag
from proof_closure import certify
from rv64 import ROOT

ROOTS = tuple("Reduction."+name for name in (
    "bounds", "idempotent", "regroup", "earlyClamp", "lateClamp", "referenceCons",
    "foldExact", "sequential", "split", "tileInvariant", "fusion", "project", "countBound",
    "frameBound", "halfBounds", "roundTrip", "splitInjective", "staged", "compiledTail"))
OPERATORS = {"eq": "=", "gt": ">", "ge": "≥", "lt": "<"}


def predicate(index, op, threshold):
    if type(index) is not int or not 0 <= index < 6 or op not in OPERATORS:
        raise ValueError("invalid numeric predicate")
    if type(threshold) is not int or not 0 <= threshold < 1 << 64:
        raise ValueError("invalid unsigned threshold")
    return f"decide (r {index} {OPERATORS[op]} {threshold})"


def model(tests, total):
    # No token, identifier, source path, search text or package code
    # is inserted into the theory. Only bounded decimal naturals and
    # this fixed operator vocabulary can specialize the local proofs.
    if total is not None and (type(total) is not int or not 0 <= total < 6):
        raise ValueError("invalid sum column")
    measure = "fun _ => 0" if total is None else f"fun r => r {total}"
    chosen = "xs"
    mask = None
    for test in tests:
        gate = predicate(*test)
        chosen = f"({chosen}.filter (fun r => {gate}))"
        mask = gate if mask is None else f"({mask} && {gate})"
    if mask is None:
        chosen = "xs.filter (fun _ => true)"
        fused = "fun _ => true"
    else:
        fused = "fun r => "+mask
    proof = "rfl" if len(tests) < 2 else "unfold fused chosen\n  simp only [fusion]"
    instance = f"""
namespace Reduction
def chosen (xs : List Row) : List Row := {chosen}
def fused : Guard := {fused}
def measure : Measure := {measure}

theorem staged (xs : List Row) : xs.filter fused = chosen xs := by
  {proof}

theorem compiledTail (tiles : List (List Row)) :
    mergeTiles fused measure tiles =
      bounded ⟨(chosen tiles.flatten).length, ((chosen tiles.flatten).map measure).sum⟩ := by
  rw [tileInvariant]
  unfold reference
  rw [staged]
end Reduction
"""
    return (ROOT/"proofs/Reduction.lean").read_bytes()+instance.encode("utf-8")


def verify(pipe):
    from vesh_build import predicates
    args = pipe.stages[-1].args
    if not {"count", "sum"}.intersection(args):
        raise CliDiag("E_BUILD", pipe.stages[-1].offset, "verification requires a count or sum")
    names = pipe.stages[0].output.names
    total = names.index(args["sum"]) if "sum" in args else None
    tests = tuple(predicates(pipe))
    certificate = certify("Reduction", ROOTS, source_text=model(tests, total), large=True)
    return {"schema": "nocturne.reduction/1", "scope": "decoded rows to numeric aggregates",
            "inputs": names, "outputs": pipe.output.names, "filters": len(tests),
            "certificate": asdict(certificate)}

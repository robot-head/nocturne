# Locked dependency calculus

A solver input contains a count followed by rows in dependency-first order.
Names have dense slots fixed by the package closure. Each row is four
unsigned 64-bit words for slot, version, effective ceiling and edge count.
Each edge is four words for child slot, minimum version, exclusive upper
version and grant. A version uses three 21-bit components. Up to 4096
packages and 65536 edges fit one closure.

`solve` checks the graph once using four donated words per package. An
edge can point only to an already checked slot. Every slot except the
last must have a later consumer. These properties exclude cycles and
unreachable vertices. Grants can only shrink from a parent to its edge,
and must cover the child's ceiling. The host policy covers every vertex.

[The Lean checker](../../proofs/Astral.lean) checks the same evidence with
an explicit parent witness for each non-root package. Theorems establish
rank descent, acyclicity, reachability, version bounds, per-edge delegation
and the host capability ceiling. [The reader](../../tools/Resolve.lean)
turns decimal words into the witnessed graph. A host admission requires
agreement on the selected root. The proof is over the typed Lean graph.
Independent implementations of parsing, solving and native execution
remain in the trusted boundary.

Run `python3 scripts/test_calculus.py` with Vesper and Lean 4.37.1 available.
Run `python3 scripts/proof_gate.py` for a fresh kernel replay of every
listed theorem and an explicit three-axiom check. Only the checked-in
model and reader are elaborated. The audit does not create a reusable
certificate for a third-party archive.

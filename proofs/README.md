# Local proof checks

Set up the pinned [Vesper Logos tools](../astral/#proof-carrying-grafts),
Lean and a native Vesper compiler first. From the checkout root run

~~~sh
python3 scripts/proof_closure.py
python3 scripts/test_proof_closure.py
~~~

These commands rebuild the Astral dependency model and Workspace merge
model, then request the exact public theorem lists maintained beside each
model. The Vesper auditor replays each fresh artifact through the Lean
kernel, checks the axiom policy and identifies the artifact inventory.

[ProofClosure.lean](../tools/ProofClosure.lean) is a second, local adapter
to the external Logos kernel bundled with the upstream `logos42` setup.
It loads that same artifact with trust level zero, verifies theorem ownership
and feeds the named roots and required primitive implementations to the
pinned Lean exporter. The checker receives the complete exported dependency
closure with a typed declaration inventory. It must check every entry and
validate the required primitives. Each run verifies the tool bindings and
repeats all 42 raw controls. The local report records separate BLAKE3 IDs
for the model, artifact, adapter, exporter, kernel, inventory and terms.

The external checks cover the requested roots and their dependencies.
Vesper's own full-import check remains separate and uses the unmodified
upstream adapter. Neither route establishes that all host code refines
the Lean models. Both trust the configured tool installation, the exporter,
the OS and the local sources. The adapter never elaborates an archive's
Lean payload. Only the host may supply models and theorem names.

## Wasm descriptors

[Sandbox.lean](Sandbox.lean) states memory and funcref table quotas,
allocation failures, access bounds, host-import exclusion, segment
ordering and fuel consumption. Its witnesses include overlapping writes,
a successful zero-capacity table, and both short and absent allocations.
The separate [module replay](../scripts/wasm_proof.py) regenerates the
plan from the binary and appends a theorem about that exact descriptor
to a private copy of the local source. The only variable inputs to Lean
are checked natural numbers and booleans. A BLAKE3 binding covers the
Wasm, resource limits, descriptor and image identity. The descriptor
theorem proves successful instantiation under the stated allocations.
The host must separately check actual allocations before entering a
guest. The proof assumes a faithful parser and image binding. It covers
the boundary model and leaves instruction selection to the compiler.

## Compiler release check

`sh scripts/test-codegen.sh` rebuilds 15 Lean modules from the Vesper
revision in [tools/vesper.rev](../tools/vesper.rev). Its three independent
root lists cover instruction selection, RV64 simulation for ordinary and
compacted rows, and checked, caught, uncaught and aborting image edges.
The test runs Vesper's Lean auditor directly to allow large dependency
graphs more than the CLI's five minutes. It checks the same axiom policy,
module paths, immutable build inventory and named roots. The external
Logos kernel then checks the exported closure for each list. The final
JSON line binds the source, artifact and checker identities to the results.

This is an upstream model audit at test time. It does not establish
compiler-wide correctness or prove the lowering of an individual binary.
The native guest path checks per-build certificates separately. The
Cranelift compatibility path relies on Wasmtime for instruction selection.

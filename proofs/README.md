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

## Source certificates for kernel arithmetic

The complete-coverage [receipt runner](../scripts/source_receipts.py)
checks 14 production functions with 34 postconditions. The contracts
cover frame selection, allocation and release masks, hart acknowledgement,
interrupt masking, DMA progress and slot offsets, the submission tail,
the Sv48 shift and VPN bounds, both disjoint cuckoo banks, physical
address assembly and exclusion of live and retiring translation slots.

~~~sh
VESPER=$(sh scripts/build-vesper.sh --locked) || exit 1
export VESPER
sh scripts/vesper-source.sh
python3 scripts/source_receipts.py --out evidence
python3 scripts/source_receipts.py --replay evidence
python3 scripts/test_source_receipts.py
~~~

Use Lean 4.37.1 and the Wasmtime 51.0.1 CLI. Each run uses the pinned
Vesper sources for the kernel-audit exporter and the Lean certificate
modules. The published compiler builds the exporter directly with
`vesper build --target wasm32-wasip2`. This can take several minutes.
The exporter uses the same `VESPER` binary as the kernel and workers.
The [Linux archive pin](../tools/vesper-linux.json) records its wave,
main revision and checksum. The build ignores `VESPER_STAGE2` so an
older bootstrap component cannot silently change the verifier.

The verifier receives each actual straight-line expression with its
adjacent verification clauses. Named constants are expanded only from
same-width unsigned literals in the same module. The runner requires
an exact list of permitted assumptions, one word model and one word
refutation per postcondition. Cold search has a budget of 2,097,152
steps for the two-variable 64-bit mask formulas. The checker replays
the entire stream with no search, compares every regenerated obligation,
then passes the exact manifest and stream to KernelReceiptMain with no
trusted declarations. The independent checker must echo both inputs
byte for byte. The saved input.ves is for inspection. Replay always
derives the claim from the current checkout.

The DMA slot receipt covers the page offset before adding the queue
base. The [DMA replay](../tests/dma/src/lib.ves) covers all sixteen
pages of the highest addressable window including the final byte.
The source certificates check fixed-width expressions under their preconditions.
Call sites, compound transitions and platform code need separate evidence.
[Dma.lean](Dma.lean) proves the exact byte interval admitted by the
subtraction checks and bounds both translation results. It covers all
legal queue bases and distinct frame numbers. The second half projects
the ring onto one published loan. A return requires its command completion
or a matching queue stop and drain, then revocation and the exact IOTLB
fence in that order. Cancellation alone leaves all three gates unchanged.
A cancellation at any point before return forces reaping. Three example
traces exercise normal completion, late cancellation and shutdown.
The model assumes authentic events, a fresh queue epoch and the caller's
phase and identity checks. It does not model device timing or prove the
Vesper-to-machine translation. Run the external check with
`python3 scripts/test_proof_closure.py ExternalReplay.test_dma`.

The [doorbell test](../scripts/test_doorbell.py) binds the strong-update
signature to the production body and checks invalid exits and discarded
results. The [control-plane proof](Reconcile.lean) covers productive ticks
and quiescence under the [pod assumptions](../pod/README.md).

## Machine policy

[Machine.lean](Machine.lean) models the exact VPKG capability bits used
by the [machine checker](../astral/machine/). The theorems cover the two
independent ceilings, volume access, display and broker DMA, keyboard
authority and its display prerequisite, origin, service and boot method
identity, the serial x86-64 UEFI restriction, unchanged privileges for
a compiled service, SIMD, board parameters,
equality of both task images under zero expansion and invalidation of a
live decision on a generation change. The model assumes authenticated
profile lookup and correct byte comparison. It does not prove that the
linked machine code implements the kernel.

Run this check from the root with the Logos environment set up as above.

```sh
PYTHONPATH=scripts python3 -m unittest -v test_proof_closure.ExternalReplay.test_machine
```

The test compiles a fresh module, checks all 31 named roots with
Vesper's Lean auditor, then replays the exported dependency closure with
the external Logos kernel and checks all 42 controls.

## Vesh numeric reductions

[Reduction.lean](Reduction.lean) defines an unsigned reference query over
decoded rows and a streaming implementation with saturating registers.
It proves that early and late saturation agree, any partition into tiles
gives the reference result, successive filters fuse, column selection
respects projection, a count fits its frame, and splitting a sum into
two ordered 32-bit words is lossless.

```sh
bin/vesh --build examples/vesh/slow.vesh --verify-reduction -o build/verified-slow
python3 scripts/test_reduction_proof.py
```

[The adapter](../scripts/reduction_proof.py) resolves each field
against the source schema shared with the emitter. It specializes
two further theorems using only bounded column ordinals, unsigned
decimal constants and four fixed comparisons. The first proves
equivalence of the separate and fused predicates. The second equates
the tiled reduction to a count and sum over the staged filters for
every input partition. A count-only query uses a zero measure.

The command checks the 19 named roots and runs the Logos controls
before invoking the native compiler. A failure publishes no executable.
On success its JSON report identifies the source, generated Vesper
entry and output file by BLAKE3, alongside the model and proof evidence.
These identifiers are local build records. The proof starts at numeric
rows and ends at aggregate registers. It assumes correct parsing, field
binding and ordered input. It excludes scanner correctness, native code
generation, platform startup, IPC delivery and timing.

# Atelier

Run `sh scripts/test-atelier.sh` from the repository root with the pinned
Vesper compiler. All editor checks run on the local machine.

## Completion policy

[Marks](marks/) distinguishes type, linear ownership, resource budget,
passing mode and model mismatch. Each bit names an obligation in the
current context. A proposal with an equal number of other resources fails.
The [rope update](mark-tree/) consumes and reuses a destination hole under
`@fip`. Allocation of the initial tree belongs to its caller.

The [ranker](ranker/) scores at most 64 proposals with a fixed 4 by 16
signed Q8 projection and a deterministic capped softplus. Up to 128
accepted completions feed Nocturne's [KV service](../services/kv/).
It matches the current context to prior decisions using a one-hot query,
BF16 keys and values, and online softmax. The active decode sequence
must be returned with every reserved page scrubbed before publishing any
score. A rejected candidate has a mark and no score. An invalid batch
never returns a partial set of decisions.

The default projection encodes local preferences, with no pretrained
language model. A caller can supply different Q8 coefficients. A ranking
is advisory. Context IDs and model brands are local, and the checker
must still accept the complete edit.

The executable bootstrap builder declines programs with `DetFloat` effects.
The [native replay](../scripts/native_replay.py) uses Vesper's library
emitter with post-emission verification and checks the full 64-bit return
value of the test entry point.

## Vesper frontend

[Frontend](frontend/) links the pinned Vesper recovery parser and semantic
highlighter into the editor. The [table reader](../scripts/atelier_front.py)
checks declaration ranges, node parents, receiver paths, diagnostics,
UTF-8 boundaries and the full token partition. Each call has a 1 MiB
source limit and a 4 MiB result limit. Refusals become marked document
roots. All coordinates are UTF-8 bytes. Folio translates them to Unicode
scalar or UTF-16 positions using its rope summaries.

## Revision and dependency queries

[Revisions](../scripts/atelier_revisions.py) holds ordered declarations
over immutable Folio roots. A contained edit reparses one complete function.
A split, an edit to a header, a new recovery site or an uncertain boundary
triggers whole-module recovery. Locations are relative to each declaration,
so a changed length can move the following intervals without rebuilding
their contents. Prefix and suffix arrays still take linear time to splice.

Queries are demanded by declaration. A direct caller can reuse a result
across private body edits. A change to a public signature or its effect
grades invalidates it. The [quotient](../contracts/atelier.ves) hides the
private edit counter. Full token sequences, including public type layouts,
generic bodies and opaque syntax, are compared after hashing. The short
caller key alone is insufficient. The cache serves editor queries over
declared interfaces. Compilers and proof verifiers perform their own checks.

## Modal lifelines and hole contexts

[Scope](../scripts/atelier_scope.py) uses declaration-relative UTF-8 ranges
for parameters, local names, explicit transfers, annotated destinations,
named holes, uses after a move, LIFO inversions and possible early unwinds.
A borrow never creates a linear obligation. An alias becomes visible after
its initializer. A shadowed owner disables direct suggestions, and nested
model directives expire on leaving the block.

A literal Fuel upper bound is reduced by the straight-line operator and
declared call costs seen so far. Stack reserves a frame for the caller.
Symbolic grades remain visible and unknown budgets stay unknown. These
are navigation hints. Only the compiler can decide ownership across
arbitrary branches, check exact costs and accept the completed module.

## Sundance goals

[Goals](goals/) uses the toolchain's QF_UFBV solver. A query carries one
unsigned width, at most 128 terms and 512 input bits. The [expression
reader](../scripts/atelier_sundance.py) handles checked and wrapping
arithmetic, comparisons, short-circuit logic and named unary model functions.
The latter are uninterpreted and constrained by equal-argument congruence.
Checked arithmetic also contributes a definedness condition.

An exhausted gate or proof budget produces an unknown result. Unsupported
syntax, a rejected term or an incomplete model cannot earn a proof. A second
satisfiability check distinguishes unreachable assumptions from proof.
Before display, a separate integer interpreter re-evaluates the assumptions,
all model applications and the reported failing goal. These are local
editor queries. Installing a package still requires its own certificates.

[Lense](../scripts/atelier_obligations.py) builds the verification conditions
for a straight-line sequence of immutable locals or a single unsigned
induction variable. Inline requires and ensures clauses and the repository's
matching predicate functions are supported. A loop yields distinct entry,
guard, update and preservation checks. The inductive step ranges over a
fresh arbitrary state. The exit check assumes the invariant and a false
guard. Each result applies to its own reachable path. A later proof of a
postcondition says nothing about earlier checked arithmetic failures or
termination. Unsupported translations produce one refusal.

## Chronicle

[Chronicle](../scripts/chronicle.py) records a sequence of boundary replies,
writes, capability changes and peer deliveries. A receipt is 16 bytes.
The [indexer](chronicle/) decodes the wire schema and checks tick order
using pinned append slots. The 32-bit payload tag helps catch mistakes.
Store the BLAKE3 root separately in trusted metadata to bind the entire
recording, including the source revision. Anyone with the recording can
read its contents, so choose which effects to record accordingly.

Replay checks the operation, capsule, source position and request before
returning a saved reply. The handler is never called during replay. A
cursor can apply and undo receipts, follow capability parents, locate a
failed assertion and inspect zero-based debug memory with writes and DMA
overlays. This includes only instrumented effects and debug memory.
Uninstrumented process state cannot be recovered. There is one writer
per log and a limit of 65,536 events and 32 MiB.

## Code and proof views

The [machine lens](../scripts/atelier_machine.py) builds a temporary
standalone source snapshot. It reads the emitted bytes without running
the inspected program. RV64 uses verified codegen, checks the executable
layout and decodes every instruction with Capstone. The sealed image has
no line table. The eBPF lens pairs Vesper's stack and path checker with
the actual XDP section, including double-slot instructions and BTF line
records validated against the editor text.

The [proof view](../scripts/atelier_proof.py) extracts the Lean model
and indexes contract, admissibility and fuel declarations. Viewing
extracted source grants no proof status. A full replay is available for
the two exact local policy revisions. It regenerates the model and checks
the nine local witness, termination and correctness theorems in Lean and
Logos. An edit invalidates the source binding. Both the source and
artifact hashes accompany their views. Compiler backend theorems have
their own release check in `scripts/test-codegen.sh`.

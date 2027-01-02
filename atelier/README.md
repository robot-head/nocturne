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

## Standalone semantic checker

The [query component](checker/) calls the pinned Vesper
`@vesper/check-lower-input` checker directly. It receives immutable
source bytes and returns the compiler's primary and related byte ranges,
messages and help text. The [host](../scripts/atelier_checker.py)
validates the fields, rejects any host imports and creates a fresh
Wasmtime store per query. A query may use 256 KiB of UTF-8 source, 512
MiB of guest memory and a response of at most 4 MiB. The complete compiler
component can take minutes to compile on first use. Wasmtime's local
compilation cache and the per-process engine amortize that cost.

The [completion service](../scripts/atelier_completion.py) recognizes
direct expression holes. It proposes visible values, literals and calls
with compatible arguments. A bounded local ranker considers up to 64
candidates. At most eight resulting standalone modules reach the full
semantic checker. Only candidates that pass can appear as ghost text.
The preview belongs to one exact document revision.

## Command line

Commands emit JSON to stdout. Change the source argument to `-` for
stdin. Spans are half-open UTF-8 byte ranges in the full source. The
checker exits 2 on a non-clean report. `complete --apply INDEX` writes
the resulting source to stdout without changing the input file.

~~~sh
src=examples/atelier/handoff.ves.txt
bin/atelier scan "$src"
bin/atelier holes "$src"
at=$(python3 -c 'import sys; print(open(sys.argv[1], "rb").read().index(b"?retire"))' "$src")
bin/atelier lense "$src" --at "$at"
bin/atelier complete "$src" --at "$at"
bin/atelier complete "$src" --at "$at" --apply 0 | bin/atelier check -
bin/atelier code pod/examples/sum.ves --target rv64
bin/atelier code drivers/xdp/ingress.ves --target bpf
bin/atelier proof contracts/policy.ves --replay
bin/atelier chronicle pod/examples/sum.ves task.ncr --root "$root" --tick 2
~~~

Use the [pod example](../pod/README.md) to create the trace. Supply its
root separately. Optional `--capsule`, `--address`, `--length` and `--handle`
select the memory range and historical lineage to display.

## Folio controls

Launch `bin/vesperglass --atelier` for the interactive receipt example,
or add `--image`, `--cwd` and `--file` to work on a selected Oxbow file.
The editor keeps a separate immutable revision for each pending query.
An old answer cannot overwrite a newer document. Clicking a scope or
goal row jumps to its source. Colored lines in the gutter follow the
selected function's modal bindings.

| Shortcut | Action |
| --- | --- |
| Ctrl L | Toggle Lense |
| Ctrl K or Ctrl Shift K | Next or previous pane |
| Ctrl G | Check the entire standalone buffer |
| Ctrl J | Check suggestions for the named hole at the cursor |
| Up, Down, Tab, Escape | Choose, apply or dismiss a preview |
| Ctrl Up or Ctrl Down | Scroll results, with Shift for larger steps |
| Ctrl M or Ctrl B | Build the RV64 or eBPF instruction view |
| Ctrl P or Ctrl Shift P | Extract the Lean model or replay an admitted policy |
| Ctrl Left or Ctrl Right | Reverse or advance one trace tick, with Shift for sixteen |

Pass `--chronicle task.ncr "$root"` with the matching source file for
the Time pane. A document edit detaches the recording. The slider uses
the same reversible cursor as the CLI.

### Signed extensions

An extension sees a copy of one explicit UTF-8 selection of at most
64 bytes. It receives no path, other text, network, storage or clipboard.
The export edit_v1 takes nine i64 values. The first is the byte count.
The others contain little-endian words with zero padding. The high byte
of its i64 result is the replacement length (0–7). The remaining bytes
are UTF-8 in little-endian order followed by zeros. All ones declines.
The signed launch slots must all be zero. Atelier binds the selection
during translation and repeats the proof gate on that specialization.
The host and the bounded integer translator remain in the trust boundary.

With a provisioned Astral store and publisher, sign and stage the example.

~~~sh
python3 -c 'import sys,wasmtime; sys.stdout.buffer.write(wasmtime.wat2wasm(sys.stdin.read()))' \
  < examples/atelier/rename.wat |
  bin/astral wasm --vault demo/keys --key builder --name @local/rename \
    --export edit_v1 --arg 0 --arg 0 --arg 0 --arg 0 --arg 0 \
    --arg 0 --arg 0 --arg 0 --arg 0 > demo/rename.vpkg
bin/prism --store demo/store astral import < demo/rename.vpkg
bin/atelier extension main.ves --image project.ox --cwd work \
  --store demo/store --root "$root" --start 5 --end 8 > change.json
~~~

Use the imported root and the byte range of the token "old". The last
command emits a review plan and writes no workspace file. An unchanged
selection produces no plan and exits with status 3. The binding goes to
standard error. No system profile is switched.

### Testing and reviewing a draft

An extension can hand off a plan to either of these commands. Preview
writes a JSON description of the changes to standard output and discards
the draft. Open the same plan in Folio for a physical approval.

~~~sh
bin/atelier preview change.json --image project.ox --cwd work
bin/vesperglass --image project.ox --cwd work --write --review change.json
~~~

To keep typing until you want to review, replace `--review` with
[`--stage`](../vesperglass/#feedforward-tray). Press F12 to open the
staged plan. Both entry points use the same private Oxbow layer.

An example plan creates one file and requests a test of its contents.

~~~json
{
  "format": 1,
  "files": [{
    "path": "example.ves",
    "before": null,
    "edits": [{
      "start": 0, "end": 0,
      "text": "fn answer() -> u64 { 42 }\ntest { fn test_answer() -> bool { answer() == 42 } }\n"
    }],
    "tests": ["test_answer"]
  }]
}
~~~

For an existing file, set "before" to the lowercase BLAKE3 hex digest
of its original bytes. Each range is half-open and uses UTF-8 byte
offsets in that original file. Supply disjoint edits in increasing order.
All paths must be canonical relative paths under the delegated directory.
A plan can include up to 24 files, 128 edits and 16 tests.

The optional tests run on the staged files. Each test takes one
standalone source and a zero-argument Boolean function named test_*.
Run one from the host with bin/atelier test example.ves test_answer.
The isolated Vesper component checks the syntax and types, lowers the
test program and evaluates one entry with a fuel limit. It has no imports
or file access. Only a true result passes. A recovered parse, trap,
timeout or declined check prevents approval. This covers pure single-file
tests. No workspace build scripts are executed.

Page through the compositor's escaped diff with Page Up and Page Down.
Only the last page can accept Ctrl+Enter, after the presenter has shown
every page for this plan. Esc discards the layer. If the base generation
changed, approval fails and the user must open a fresh review. A successful
approval commits all files in one Oxbow generation. The capture option
can save a picture of the review without authorizing it.

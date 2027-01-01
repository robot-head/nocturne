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

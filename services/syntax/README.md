# Vesh syntax

The [Vesper parser](src/lib.ves) scans once into a caller-owned token
array and writes a preorder syntax tree. It accepts native Conduit UTF-8
text up to 64 KiB. The bounds are 4096 tokens, 8192 nodes and 32 nested
blocks or forks. It requires no heap or host effects.

Each token contains three little-endian u32s for its kind, first byte and
exclusive byte limit. Nodes contain four u32s for kind, first token,
exclusive token limit and exclusive subtree limit. Only a successful parse
can expose a tree. The failure high word contains the diagnostic class,
and the low word gives the source byte offset. The [host reader](../../scripts/vesh_syntax.py)
validates spans and nesting before constructing a view of the syntax.

Examples of grammar accepted by `parse` follow. Admission depends on the
tool schema, the session wallet and the upstream stream type.

```text
let cap logs = path"./logs"
try --preview draft { walk [@cwd=logs] |> vrel --sum=size }
spawn task = fork { a => walk, b => walk } join concat within 500.ms()
unlink [@dir(+lookup,+unlink)=cwd] glob(in cwd, "-*")
```

A flag has a literal `--name` and optionally `=value`. Flags precede
positionals. Double quotes recognize escaped quotes, backslashes, LF and
tab. Single quotes are literal. A variable occupies one complete token.
No replacement is rescanned for options, operators or commands. Pipe
operators are `|>`, `|>>`, `|~>` and `!>`. A pipeline can redirect one
input and one output. Durations accept positive milliseconds or seconds
up to one day.

Run `sh scripts/test-syntax.sh` for the Vesper and host boundary tests.

# Prism

[The 24 Args declarations](src/args.ves) define flag names, types, required
arguments, stream types, rights and effect ceilings. A field prefixed
`arg_` is positional. An Option is optional. A bool is a switch.
An unwrapped field of any other type requires a value. A schema may have
up to 32 fields. Flag names occupy up to eight ASCII bytes. Underscores
in a field name become hyphens on the command line.

Run `python3 scripts/prism_schema.py` to emit a Loom target for each
command under `build/prism`, with help files, completion tables and
`Prism.lean`. Each implements the four associated types of `CliTool`.
The parser and common decoder declare an empty effect row. Per-target
ceilings match Table 4. Service rights are checked separately by Vesh
against an actual wallet. The labels in a manifest confer no authority.

Each bounded argument is a one-field record. For example, `ThreadCap`
contains a `ThreadCapValue` refined to 1 through 256. The generated pure
constructor establishes that bound before returning a record. This keeps
the refinement on a scalar even for optional fields. The decoder checks
the wire value before narrowing it to the scalar type. The test suite
compares each target with the common decoder at both endpoints and just
outside the interval, and checks that Vesper rejects a literal 257 in
the real `ThreadCap` record.

The current Vesper Forge expression interface cannot consume a struct
as macro input. [The build adapter](../scripts/prism_schema.py) recognizes
a deliberately small subset of formatted Vesper declarations. It rejects
unknown field types and layouts. Vesper checks the source and independently
checks each generated implementation. The Lean witnesses prove distinct
argument keys, a 32-slot bound, the rights mask bound and nonempty numeric
intervals. They do not establish correctness of the generator.

## Packet contract

The shell supplies the key separately from the expanded value. The
[decoder](src/lib.ves) has no heap or service effects. It borrows a
schema, one packet of up to 128 KiB, and an exclusive result buffer.
All numeric fields are little endian.

* Each 32-byte schema entry contains four u64s. The first is a padded
  flag name or a one-based positional index. Next come a kind with
  required bit 8, an unsigned minimum and an unsigned maximum.
* Each argument begins with its original source byte offset (u32), name
  length (u8), kind (u8) and value length (u16). The name and value
  follow without terminators. Tags 0 to 3 identify a switch, ordinary
  value, SecretToken and explicit glob. Positionals have zero name bytes.
* Each 16-byte result slot contains a presence word (tag plus one) and
  a value. A text value packs its original packet position in the high
  32 bits and its length in the low 32 bits. Diagnostics carry a code,
  byte offset and optional undo epoch. Discard the whole result buffer
  if decoding fails.

Run `sh scripts/test-prism.sh` with Vesper and Lean 4. The suite checks
the empty effect row and ThreadCap with compile failures. It compares
every isolated parser to the shared decoder, then links all 24 targets
into a native replay with valid and truncated messages.

## Directory stages

The trusted volume service runs the [directory generator](files/src/lib.ves)
on a frozen, validated Oxbow root. A non-root grant selects the subtree.
It uses an explicit bounded cursor for each directory and emits descriptors
in bytewise preorder. It skips recursion into directories without search
and list permission. Names are resolved on that same snapshot.

The [file adapter](../scripts/prism_files.py) receives only the projected
source and destination wallets. Moves and clones stay on one Oxbow mount.
Removal requires a private layer. A glob is one typed argument. No matched
name can become an option. Scrub clears one staging page at a time, with
a fixed-work readback reduction. Neither a private clear nor an unlink
can erase earlier checkpoints, other clones or physical media.

## Column views

[Batch](../scripts/prism_columns.py) stores the same 16-lane tiles as
Conduit. Its column identifiers bind names and scalar types via BLAKE3
(the Python host needs `blake3`). Projection and filtering leave the
backing page in place. A projected view can only select a subset of its
visible columns. Text labels are interned outside the numeric columns.
A borrowed numeric frame expires when its DataLane lease ends.

[The Vesper kernels](columns/src/lib.ves) strip-mine each hot column
using the selected ISA profile and intersect the comparison result with
the active mask. Each selection has two bytes per tile. Integer sums
saturate at the u64 maximum. The host bridge checks native word alignment,
element counts, endianness and overlapping mutable borrows.

## Scanning

The [literal matcher](scan/src/lib.ves) accepts nonempty patterns of up
to 4096 bytes. A SIMD mask skips impossible start positions. Prefix
links retain overlapping matches. Each worker owns a half-open interval
of start offsets and borrows up to one pattern length minus one after
it. The [host adapter](../scripts/prism_scan.py) runs the native code
on a bounded worker pool and emits completed windows in source order.
The thread count is a maximum. The caller can checkpoint or cancel
between windows.

With no search literal, vscan emits byte offset, length and one-based
line for each input line. With a literal, it reports those fields for
every match. The `--metrics` mode reads six unsigned decimal CSV fields
per line, without a header, directly into Conduit tiles.

```text
timestamp_us,service_id,latency_us,status_code,trace_span_id,route_hash
```

LF and CRLF are accepted, including a final record without a line
ending. The first invalid byte, numeric overflow or overlong record
produces a diagnostic at the original stream offset.

## Ordering

[The two lexical RowOrder models](order/src/lib.ves) use distinct
associated run types. The mixed-order test must fail with E0200.
Both models compare the original ordinal on ties. The boxed merge front
uses checked `@fip` constructor reuse. The iterative sort works in a
caller-donated slice of (key, ordinal) pairs with an empty effect row.
It accepts at most 32 MiB of key storage.

External merging uses a 32 MiB lexical region for a `tiled(16)` tournament
of up to 1024 run heads. Each input page begins with a count and order
tag and contains up to 4096 pairs. All input pages must be strictly
ordered before the first selection. The consumer gets an ordered list of
winning runs and refills on exhaustion, so the first item on the next
page can compete before any further output.

[The external sort adapter](../scripts/prism_order.py) ranks unsigned
keys while retaining references to the original tiles. Its key runs
default to 131,072 pairs. The host provides private temporary files for
larger inputs, a separate 8 MiB cache of encoded pages and labels, and
bounded merge windows. The page cache and host interpreter overhead are
additional to the Vesper region. The pure kernels never open a file.
Display labels stay outside the comparison loop. Top without a key
takes a prefix or retains a bounded tail in input order.

## Wire formats

[The wire kernels](wire/src/lib.ves) support 1, 2, 4 and 8 byte
unsigned words in either byte order at arbitrary offsets. Bounds and
width checks precede all writes. Hex decoding checks both nibbles of
every octet before changing the destination. Frame inspection validates
the complete Conduit envelope and its payload, including schema binding
when a consumer provides an expected ID. The legacy adapter validates
UTF-8 in page-sized windows and rejects terminal controls, malformed
scalars and directional overrides before forwarding a window.

## Relational stages

An input field must be visible in the previous projection. Comparisons,
sum and sort require unsigned columns. A group key can also be text.
The adapter translates page-local text codes to shared IDs before
entering [the Vesper group table](relation/src/lib.ves). Group output
follows first appearance. The current limit is 65,536 groups.

A two-arm fork joined with `pair` feeds `vrel --join=field`. The
inner join indexes up to 65,536 right records, streams the left side
and preserves both source orders, including duplicate matches. It emits
the key once and prefixes conflicting right fields with `right_`.
A conflicting output schema fails at planning time.

## Invocation

Use `bin/prism --help` for the complete catalogue, `bin/prism TOOL --help`
for a particular schema and [Vesh](../services/vesh/) for typed pipes.
The direct interface takes directory options before the command, e.g.
`bin/prism --image example.oxbow --cwd work walk --depth 2`. Use `--`
to separate leading-dash positional arguments. The shell and direct
interface share the same typed packet decoder. Service-backed tools
also need an explicit service binding.

The Linux adapter writes table rows as newline-delimited JSON when
piped, or as a grid of escaped cells on a TTY. `--machine` requests
JSON diagnostics as well. A byte result can write a binary file or
pipe directly. Data returned to a terminal must pass the Conduit
printable-text check. The generated targets and their Lean witnesses
are separately checked by `sh scripts/test-prism.sh`.

`net-cap` lists session origins and protocols, with an optional
`--origin` filter. `fetch` streams the body of a successful brokered GET.
See [Lumen](../lumen/) for the public HTTPS and explicit loopback grants.

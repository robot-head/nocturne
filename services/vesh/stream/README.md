# Streaming Vesh source operators

A service keeps a zeroed 16-word state across calls. It checks the
page envelope with `open_page`, consumes at most 4096 input bytes
per page, feeds symbol 256 once at EOF and seals the state. Reuse
after the final page or a failed operation is forbidden. Until then
the source, filter and aggregate share the following words.

| Location | Use |
| --- | --- |
| 0–2 | byte position, line breaks, row start or KMP prefix length |
| 3–5 | pending CR, current CSV field, digit present |
| 6–11 | most recent unsigned row |
| 12–13 | saturating count and sum |
| 14–15 | closed marker and reserved word |

A step returns 0 to consume more input, 1 to publish a row or 2 for
a malformed record. Use `tile_row` before the next step to transfer
the row into a 16-lane column tile. All arrays belong to the caller.
The three sources match Prism's line intervals, overlapping UTF-8
literal byte matches and six-column telemetry. The service accepts
a final unterminated row, treats CRLF as one record boundary and
rejects an unsigned field that would overflow. A CR on its own is
retained as text and rejected as a telemetry delimiter.

Run `sh scripts/test-vesh.sh` to exercise partial matches, newline
accounting, tile positions, saturation, malformed records, output
capacity and EOF.

## Compile a stream service

With the [Vesper toolchain](../../../README.md#build-and-test-from-vesper-main)
and Zig installed, run these commands from the checkout.

```sh
bin/vesh --build examples/vesh/slow.vesh -o build/slow
printf '1,3,75,200,9,0\n2,4,42,200,8,0\n' | build/slow
# {"count":1,"sum":75}
bin/vesh --build examples/vesh/slow.vesh --target riscv64 --object -o build/slow.o
```

Select `riscv64`, `aarch64` or `x86_64` with `--target`. The default
is the host. Both forms create a new private file. The executable is
a static Linux ELF. It reads file descriptor 0, writes newline-delimited
JSON to descriptor 1 and exits with status 0 on success, 1 on an I/O
failure or 2 on a rejected stream. Earlier complete pages may have
already reached the consumer when a later record fails. Reductions
produce exactly one record after a successful EOF, even for empty input.

The [compiler](../../../scripts/vesh_build.py) checks the Vesper AST and
effect trace with an empty wallet. It accepts lexical values and a single
`vscan` pipeline with line, literal or `--metrics` input. Typed `|>` and
`|>>` edges can chain `vrel` predicates and projections, ending with an
optional `--count`, `--sum` or both. Joins, groups, sorts, additional
threads, explicit grants, redirections, jobs and transactions are
rejected before code generation. The generated loop fuses masks over
16 rows at a time. Field indices come from the bound schemas. Search
literals enter the package as data and never become program text.
A compiled literal is readable by anyone with access to the artifact.

The generated [Vesper entry point](service.ves.in) borrows the request
and receives exclusive access to the state and output slices. The build
checks the export types, direction, symbols and absence of foreign calls
against the Vesper ABI. This check does not certify the lowering from
Python or the Linux startup code. The [launcher](linux.c) supplies no
auxiliary-vector ISA extensions and has no runtime Vesper, Python, shell
or dynamic library dependency.

With `--object` the consumer supplies its own entry point and Vesper
compiler support functions such as `write` and `exit` for invariant
failures. Link the object as a relocatable ELF. Invoke
`vesper_service_feed(raw, last, state, dst)` using Vesper export ABI 2
slice descriptors as in the launcher. Supply disjoint storage, exactly
16 initially zeroed u64 state words, 0–4096 raw bytes, and enough room
for the serialized result. A 4097 × 256 byte destination always suffices.
Set `last` to 0 or 1, including on an empty page. The result is the
number of bytes written or `u64::MAX` on failure. Discard the output
on failure and start the next stream with fresh state.

Run `python3 scripts/test_vesh_build.py` to compare host and compiled
output, test the borrowed-slice export and check all three ELF targets.
The cross-target cases also execute with QEMU user mode when installed.

For pipelines ending in a count or sum, `--verify-reduction` requires
[Lean and Logos](../../../proofs/#vesh-numeric-reductions). It replays
the numeric model specialized to this plan and prints a JSON build
record on success. It leaves no executable if verification fails.

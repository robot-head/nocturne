# Conduit

[The data plane](src/lib.ves) has an empty Loom capability ceiling.
Run `sh scripts/test-conduit.sh`. A page contains at most 1 MiB. The
24-byte descriptor has the following layout. Integers are little endian.

| Bytes | Field |
| --- | --- |
| 0–3 | ASCII magic `NCD1` |
| 4–5 | Kind |
| 6–13 | Nonzero schema identifier, checked against the consumer's contract |
| 14–17 | Number of rows |
| 18–21 | Exact payload length |
| 22–23 | Zero |

1. Tables carry a u64 column count (1–64), that many distinct nonzero
   u64 column IDs, then tiles of 16 rows. Each tile holds 16 u64s for
   column zero, then 16 for column one and so on. Unused lanes must be
   zero. The consumer checks its selected schema and column order.
2. `DIAG1` rows are 32 bytes. Each stores a nonzero u32 code, u32 span
   width, u64 byte offset, u64 undo epoch and a redacted zero u64.
3. `TIL1` path tiles carry 24-byte rows. Each has a u32 primitive
   (1 line, 2 filled rectangle, 3 ellipse), four premultiplied RGBA
   bytes and four u32 coordinates limited to 0–65535.
4. `UTF8` has zero rows. Only complete, valid UTF-8 with printable
   content, LF and tab passes. C0, DEL, C1, bidi overrides and isolates
   are rejected. The legacy byte shim keeps printable ASCII cells, LF
   and tab, with a bounded continuation across partial escape sequences.
   It intentionally omits cursor motion, colors and device operations.

The kind space has no control messages. A schema ID identifies a
representation and confers no authority.

## Linux adapter

With CPython 3.11+, a host C linker and Vesper, `bin/conduit --boot`
sends [the serial card](../../brand/boot.txt) through a sealed shared
page. `--text` accepts one fully checked UTF-8 frame from stdin.
`--legacy` filters untrusted bytes incrementally. Control transactions
require the pinned Chorus sources. Run `sh scripts/test-control.sh` for
the combined data and control tests.

[DataLane](../../scripts/conduit.py) admits sealed memfd descriptors.
The receiver borrows the mapping for one context manager scope. The
shared page stays immutable and occupies its ring slot until the end of
that scope, even on an exception. The Python `post` convenience routine
copies into a new page once. A producer with a sealed descriptor can
`offer` it directly. Native validation uses the buffer protocol and
borrows the mapping without a copy. Each table view can reorder row
indices while the underlying data stays in its original tile layout.
The [Chorus control lane](../control/) remains callable when all slots
are occupied. This host harness keeps the roles in one process.

## Keeping a result visible

During `receive()`, `retain_table(frame)` can open an independent
read-only mapping of the same sealed table. It accepts only the active
object of that lane. A retained view can outlive the original descriptor
and the ring. Its owner must exit its context to release it.
[GlassTerm](../../vesperglass/#table-results) uses this to return the
slot immediately after rendering the text transcript, then scroll
and sort the same tiles without replaying the producer. The viewer
holds the dictionary associated with each individual page.

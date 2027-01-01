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
   [GlassTerm](../../vesperglass/#inspecting-command-errors) uses the
   checked range for source navigation. The local compiler and prompt
   identity supply the link. The wire conveys no path or action.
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
are occupied.

## Separate producer and terminal processes

[The Linux transport](../../scripts/conduit_ipc.py) connects one sender
and one in-order receiver over an inherited Unix `SOCK_SEQPACKET`
socket pair. A data packet contains `NCP1`, the little-endian u64
sequence starting at one, the original 24-byte descriptor and one
`SCM_RIGHTS` reference to the sealed file. No payload bytes travel in
the socket. The receiver takes ownership with close-on-exec, checks the
descriptor count and reuses the same native page validator. It supplies
its own allowed kinds, numeric table schema and column IDs.

The sender can have 1–256 unacknowledged pages. Releasing a successful
borrow returns an `NCA1` receipt carrying that page's sequence. A
retained read-only table mapping can outlive the receipt. A failed
consumer closes the channel without returning the credit. The sender
drains all outstanding receipts before sending `NCE1` with the final
sequence. A bare disconnect is an error.

The window limits cooperating producers. A peer ignoring credits is
still subject to the kernel socket queue and the receiver admits only one
page at a time. The data socket has no control transitions. The
[process tests](../../scripts/test_conduit_ipc.py) exercise all four
kinds, compare file identities across processes and check malformed
rights messages for leaked descriptors.

## Keeping a result visible

During `receive()`, `retain_table(frame)` can open an independent
read-only mapping of the same sealed table. It accepts only the active
object of that lane. A retained view can outlive the original descriptor
and the ring. Its owner must exit its context to release it.
[GlassTerm](../../vesperglass/#table-results) uses this to return the
slot immediately after rendering the text transcript, then scroll
and sort the same tiles without replaying the producer. The viewer
holds the dictionary associated with each individual page.

## Vector plots

[The Vesper producer](plot/src/lib.ves) converts 1–131,072 unsigned
samples into a single `TIL1` page. The producer needs no allocator.
Its caller supplies a destination and a budget of 1–160 intervals.
With `k` equal to the smaller of the budget and the sample count,
the page holds at most `2k − 1` paths. The maximum is 7,656 bytes.

Line records contain both endpoints. Rectangle and ellipse records
contain opposite corners of a bounding box. The origin is the top
left. Normalized coordinates run from 0 to 65,535 on each axis.
The first and last samples are inset by 1,024 units. The vertical
scale maps the minimum to 64,511 and the maximum to 1,024. A flat
series runs through the center. The long division path computes the
same floor as an unbounded integer product for the full u64 domain.

For more than `k` samples, bin `i` covers ordinals from
`floor(i*n/k)` through `floor((i+1)*n/k) - 1`, inclusive. A filled
vertical band spans the minimum and maximum in each bin, and lines
join its final observations. Smaller series connect each sample and
add individual markers for up to 32 points.

[draw](../../scripts/conduit_plot.py) gathers one numeric column and
borrows the destination mapping exclusively for the Vesper call.
`DataLane.produce` closes that mapping, truncates the page to the
reported extent and seals it. The same admission check used for an
external descriptor validates the sealed frame. An error leaves the
ring unchanged. The individual marks have no control semantics.

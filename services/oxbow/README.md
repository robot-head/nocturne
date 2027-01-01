# Oxbow

Run `sh scripts/test-oxbow.sh`. The [journal coordinator](src/lib.ves)
borrows an immutable staging batch. It selects nonempty extents at or
after the requested epoch, then requires exactly one epoch and increasing,
non-overlapping LBAs within the volume. It checks every range and the
destination size before touching output. Each 24-byte descriptor contains
the first LBA, block count and transaction epoch in little endian.
The two staging headers borrow disjoint intervals at the same call.

The NVMe collector consumes a snapshot of up to sixteen phase bits from
the acquired CQ. It stops at the first unavailable or invalid completion,
including a stale CID. It rechecks each wire CQE against the live ring.
The caller retains responsibility for revocation and completion delivery.

Vesper requires an owned record behind a borrowed generator parameter
and rejects retained slice views. The replay runs through the JIT and
native compiler. A negative check requires E0320 for a yielded mutable
borrow.

## Volume format v1

[The root codec](volume/src/lib.ves) uses little-endian, 4096-byte blocks.
Block numbers 0 and 1 are alternating checkpoints. Blocks 2–9 form the
foreground commit ring. File data begins at block 10. The encoded device
size ranges from 11 to 4096 blocks. This first layout supports 31 named
objects, byte names up to 40 bytes and eight data blocks per file. Inode 1
is the implicit root. Inode numbers increase monotonically, even on reuse
of an empty row. A failed edit never modifies the input root.

| Header byte | Contents |
|---|---|
| 0 | Eight magic bytes `NOSPLIT1` |
| 8 | Nonzero volume identifier, u64 |
| 16, 24 | Current and parent generation, u64 each |
| 32, 36 | Parent CRC-32C and device block count, u32 each |
| 40, 48 | Next inode and used row count, u64 each |
| 56–123 | Reserved, zero |
| 124 | CRC-32C of the whole block with this u32 field zeroed |

The next 31 rows are 128 bytes each. Each has an inode and parent at
offsets 0 and 8, a u32 file length at 16, mode and name length bytes at
20 and 21, two reserved bytes, and the name at 24. Starting at 64, each
pair of u32 words identifies a data LBA and its full-block CRC-32C.
Unused bytes and free rows must be zero. Mode bits 1, 2 and 4 mean read,
write and execute. Bit 8 marks a directory. Directory entries must be
rooted and acyclic. A name is unique within its parent and every live
data LBA has one reference per root. Checksums cover accidental damage
and incomplete writes. They provide no origin authentication.

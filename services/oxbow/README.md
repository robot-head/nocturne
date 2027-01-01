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
| 56 | Reflink feature, 0 or 1 |
| 57–123 | Reserved, zero |
| 124 | CRC-32C of the whole block with this u32 field zeroed |

The next 31 rows are 128 bytes each. Each has an inode and parent at
offsets 0 and 8, a u32 file length at 16, mode and name length bytes at
20 and 21, two reserved bytes, and the name at 24. Starting at 64, each
pair of u32 words identifies a data LBA and its full-block CRC-32C.
Unused bytes and free rows must be zero. Mode bits 1, 2 and 4 mean read,
write and execute. Bit 8 marks a directory. Directory entries must be
rooted and acyclic. A name is unique within its parent and data
LBAs are unique unless the reflink bit is set. With sharing enabled,
every reference to a given LBA must have the same checksum and file
block index. A raw put cannot introduce aliases. Only a clone from
a checked readable file can share existing pages. The first clone
activates the feature. Older readers reject roots with this extension.
Use a matching reader for recovery after enabling sharing. Checksums cover accidental damage
and incomplete writes. They provide no origin authentication.

## Streaming recovery

[Recovery](recovery/src/lib.ves) has an empty capability ceiling. It
requests one LBA at a time and accepts exactly 4096 bytes in response.
Supplying a different block, short input or another response after the
terminal state invalidates the scan. The state uses two root buffers and
a bitmap of the data pages retained by the checkpoints and journal.
Even a full volume with maximum-size files takes at most 2490 requests.

The scan validates both checkpoints and their referenced data. It checks
the checksum of each complete page and the zero padding beyond EOF.
Conflicting volume IDs or two different valid roots at the same epoch
fail recovery. The newest valid checkpoint starts a walk over the eight
physical log slots. Each successor must match the generation and parent
checksum of the accepted root. A gap ends the chain. The scan continues
to identify abandoned records that must be retired before reusing space.

`bin/oxbow disk.oxbow verify` opens a regular file read-only under a
shared lock. The [image adapter](inspect/src/lib.ves) supplies the
requested blocks. The JSON report includes the selected generation,
checkpoint slot, records to retire, first free block and read count.
A successful report means a consistent state can be recovered. Damaged
or incomplete newer transactions may have been discarded. The command
does not repair or checkpoint the image. Supply `--volume ID` before
`verify` to accept only checkpoints belonging to that volume.

[Comparison tests](../../scripts/test_recovery.py) check the exact root
and retention decisions against the independent host mount through log
wraparound, reflinks, a full device, torn writes and page corruption.

### Publishing a recovered root

The same Vesper package builds a bounded sequence of writes for a
single-page transaction or a two-slot checkpoint. Pass the recovered
mount, current root, candidate root and either one padded data page or
an empty slice to `commit_plan`. The planner checks the parent CRC,
the generation link and every file reference. An inherited page must
have the same checksum, file offset and live length. The one new
reference must use the next free block and match its complete payload.

Walk `action` in increasing step order through `STEPS`. Skip absent
actions. Zero obsolete records first. At ring wrap, write the current
root to the alternate checkpoint before overwriting the oldest journal
entry. Write any staged data before its journal record. Each step needs
a durability barrier. On failure discard the cached mount and recover
from the device. After the last barrier the returned mount and proposed
root replace the old pair.

The in-memory allocator conservatively retains pages until the next
`checkpoint_plan` or remount. A full checkpoint writes the active root
to both checkpoint slots, alternate first. Only then may pages unique
to superseded roots be released. The [transaction tests](../../tests/recovery/)
cover a deleted page still held by a log, a damaged payload, two
successive wraps, the cleanup mask and checkpoint order.

## Disposable image and recovery

With a matching Vesper toolchain, Python 3.11+ and a host C linker, try
the following commands in a fresh directory or change the image path.
`new` creates an exclusive regular file. Every mutating command reports
the durable generation. `get` writes raw bytes to stdout.

```sh
bin/oxbow sample.oxbow new --blocks 256
bin/oxbow sample.oxbow mkdir notes
printf 'Vesper\n' | bin/oxbow sample.oxbow put notes/hello
bin/oxbow sample.oxbow get notes/hello
bin/oxbow sample.oxbow reflink notes/hello notes/copy
bin/oxbow sample.oxbow list notes
bin/oxbow sample.oxbow checkpoint
bin/oxbow sample.oxbow verify
bin/oxbow sample.oxbow info
```

The [host device adapter](../../scripts/oxbow.py) locks a regular file
for the mount. It uses a 32-page read cache. Changed pages are written
out of place and flushed before a commit root is published and flushed.
The caller may then continue. An independent worker copies a frozen root
to the inactive checkpoint. Ring wrap requires a checkpoint before the
next slot can be reused. The allocator retains pages referenced by both
checkpoints and the intervening records. When space runs low it
can write the latest root into both slots in turn, then reclaim older
pages. Changed pages still require enough space for a separate copy.

Recovery validates each candidate and its data. It starts with the newest
valid checkpoint and follows an unbroken chain of exact generation and
parent CRC links. A gap stops replay. A later commit retires any detached
suffix first. A failed write blocks further operations until the volume
is reopened. An optional `--volume` enforces image identity.

The test suite stops foreground and background processes at persistence
boundaries, exercises partial block writes and corrupted media, and
checks a concurrent snapshot and multiple ring wraps. This is a host
file implementation with explicit barriers. It has no physical NVMe
power-loss or computational-storage certification.

## Nested edits and dry runs

[Layer](../../scripts/semisolate.py) freezes a root and retains its live
pages. Changes stay in private memory until explicit commit. Layers can
nest and a parent cannot close or commit while its children are active.
Leaving a scope discards its uncommitted pages. A mounted volume can
continue serving an independent writer. A layer that loses that race
can still read its snapshot, but its commit fails with `EAGAIN`.

`diff()` identifies each changed directory slot, its old and new paths,
sizes and operation. A caller can commit the entire change or pass slot
numbers to select a subset. Replacement of one entry by another in the
same slot is indivisible. Oxbow checks the chosen root for dangling
parents, cycles, name collisions and address reuse before publishing
one generation. The inode counter advances past all privately assigned
numbers. Inner commits only update the parent layer. The outer commit
uses the usual data and root barriers.

Run `python3 scripts/test_semisolate.py`. The tests include selective
commit, nested rollback, authority checks, a stale reader over multiple
checkpoints and process exits before each foreground durability step.

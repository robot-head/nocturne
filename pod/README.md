# Pod transport and local isolation

Run `sh scripts/test-pod.sh` from the repository root.

## Mount handoff

A [domain](domain/) seals the mount metadata in a Vesper capsule.
Handoff uses the recipient's dynamic control interface and a pinned
single-producer audit buffer. A full buffer, stale length or invalid
domain returns custody to the caller. The receiver must open the capsule,
match the mount and generation and respect read-only access.

Restart notices use a separate one-place atomic mailbox. Publishing with
AcqRel returns any displaced notice. Claiming consumes the current slot
once. No filesystem rights travel through these notices.

## Remote transfer

The [transport](transfer/) uses Vesper Chorus's software RDMA fabric.
A 24-byte `NCXL` header has a big-endian magic followed by the
little-endian group ID, 4 KiB page count and p-log sequence. Both
endpoints check the complete sequence even though WRITE_WITH_IMM
carries only its low 32 bits. A transfer accepts one to sixteen pages.

The origin's source stays busy until the work completion. The receiver
checks the immediate notification, deregisters its window, verifies
that the old grant cannot be read and compares the delivered bytes.
Timeout tests retire the window before progress or drop the volatile
image before persistence. The [host bridge](../scripts/pod_transport.py)
only returns data after the completion and both deregistrations. A
successful write still requires a separate durability acknowledgement.
This runs on one machine with software endpoints. Physical RNIC and
CXL decoder programming require a provider.

## Coordination

The [ledger](ledger/) runs with an empty capability ceiling. A 128-byte
record holds one group, its current image and owner, an optional replica,
and at most one in-progress window. It holds no private page contents.
The single writer computes transitions in fresh storage. A busy leaf
in the 64-frame bitmap or an exhausted generation counter denies the
request. The bitmap stays reserved during quarantine.

Opening a window advances the epoch and suspends execution. A matching
persist receipt can promote the target at final retirement. A timeout
without that receipt restores the old owner under a new lease. A group
revocation cancels promotion, even after persistence, and leaves the
retirement obligations intact. This host profile models one participating
hart per endpoint. The Nucleus separately tracks the mapping's hart set.

[The state exploration](../scripts/test_pod_ledger.py) executes the
compiled Vesper decision on every reachable ordering of persistence,
invalidation, drain, both hart acknowledgements, revocation and finish
for a transfer. It checks all 39 states for each combination of move
or replication and Type-2 or HDM, including the three terminal results.

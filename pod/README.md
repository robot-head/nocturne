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

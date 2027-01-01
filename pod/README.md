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

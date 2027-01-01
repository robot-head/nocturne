# Local-first workspace sequences

`sh scripts/test-workspace.sh` checks the Vesper event graph in the
evaluator, JIT, native executable and shared-library adapter.

Each immutable insertion carries a Lamport time, replica, parent ID,
left or right side and a payload. Deletion has an ID of its own and
names a prior insertion. The root has ID (0,0) and only right children.
A parent must have a strictly smaller time. Concurrent children on one
side are ordered by (time, replica). Children of deleted nodes retain
their positions. A local run follows its first insertion as a series
of right children. An in-order traversal therefore visits a concurrent
sibling's whole subtree before its next sibling.

[The native functions](src/lib.ves) operate on sorted packets of five
u64 words per event and borrow all scratch space. The merge output
identifies which payload to retain, requiring an explicit equality check
for a shared ID. Reconstruction uses binary search for parent links,
linear space, and constant call depth even for long runs. It builds the
transient tree from the immutable events, then releases the tree.
The adapter publishes only after validating the entire replacement.

[The host adapter](../../scripts/workspace.py) shares immutable states
on fork. A domain and a 128-bit document ID separate event graphs.
The NWD1 envelope uses little-endian fields, length-prefixed payloads
and a trailing BLAKE3 digest to detect corruption. Peer authentication
belongs to the transport. The TEXT domain carries one Unicode scalar
per insertion. Other domains must validate their own payloads. An
envelope is bounded to 64 MiB and 1,048,576 events. The reference adapter
reconstructs the graph at a published edit boundary and retains tombstones.
It has no automatic tombstone collection or sub-frame latency guarantee.

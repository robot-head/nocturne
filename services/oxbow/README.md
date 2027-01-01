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

# Strata services

The namespace stores up to 32 bindings. The directory server interns name
components by exact bytes. IDs 0 and 1 are reserved. A walk starts at a
binding already authorized by the caller and accepts up to 16 components.
Every directory on the descent must permit search. Mount crossing requires
an explicit flag. A stale namespace epoch invalidates the request. Metadata
carries no authority to open or modify a file.

`@nocturne/strata` uses a 64 KiB lexical scratch region and a caller's
longer-lived region. A successful lookup copies one dentry, commits the
destination watermark and charges one entry to the cache. Scratch is
rewound on both paths. Callers must reserve enough space in the destination
for their entry budget. There is no general allocator in these packages.

Run `sh scripts/test-services.sh`. Both packages have typed lint checks.
The generic promotion test runs as a native executable because the package
evaluator declines the cross-region generic. The rejection cases check
region identity and use after rewind.

## Virtual memory

`vma.ves` stores 16 ordered, nonoverlapping, half-open reservations per
address space. File offsets are in pages. A read fault in a copy-on-write
area grants a read-only leaf. A write plans up to three areas in a scratch
slot arena. The caller supplies the authenticated backing page and a
disjoint donated destination. Commit checks the root incarnation, revision,
source, capacity and quota before copying the full 4 KiB and publishing
the split. Every rejected plan leaves both the destination and VM intact.

These records describe policy. The pager must use a distinct live root
identity per address space, hold the VM exclusively during commit and
order publication and teardown with the nucleus mapping and fence tokens.
Dropping a reservation releases accounting only.

## Frame metadata and reclamation

The [page daemon](frames/src/lib.ves) owns a 16-lane tiled sequence. The
unprivileged worker has its own explicit `Alloc` capability.
Its metadata contains no frame authority. Pin overflow, stale completions
and epoch regression fail closed. A write racing an outstanding flush
keeps the page dirty regardless of how that flush completes.

The vector sweep masks unused lanes. AVX2 and AVX-512 machines maintain a
compact candidate column for wider loads. Baseline128, SVE2 and RVV use the
same 16 initialized lanes with a portable scalar fallback. The native
regression compares the selected path with the scalar result at every
length from 1 through 131. Feature dispatch only exercises hardware
available on the test host.

Cold runs are split at owner boundaries. The [scrub queue](frames/src/reclaim.ves)
reverses incoming batches iteratively and joins batches by lazy
concatenation. Popping a partial extent leaves the suffix queued. The
stress case checks FIFO order, batch transfers and mid-drain enqueues
on a 512 KiB stack.

## Pulse page clearing

`sh scripts/test-pulse.sh` uses the Vesper standard library from the
recorded compiler revision. Set `VESPER_SOURCE` to an existing matching
checkout to use it offline. The native build needs the companion Pulse
runtime. Both worker arms receive disjoint `out` intervals of a byte
slice. The ordinary entry accepts 1–16 whole pages. The deadline entry
accepts an arbitrary whole-page range and checks a monotone clock at
four-page intervals. It returns the count of completely cleared bytes
and a separate timeout indicator. The owner must withhold the rest.

This is cooperative cancellation. Clock durations use the caller's ticks.
The test crosses clock wrap, checks the boundary of a partially completed
operation and compares both exterior sentinel bytes after every run.

## Cache and fault policies

The frame daemon builds an offer from the first 64 clean, unpinned rows
belonging to the pager's requested owner. It exposes dense ranks. Its
default victim is the first eligible row, and the ranked policy chooses
the fewest hits with oldest access as the tie breaker. The table version
changes on each successful metadata mutation. Saturation disables future
offers. The pager recomputes the offer under exclusive access before
queuing a single frame for scrubbing. Queue failure leaves it resident.

A sequential request permits a speculative next-page read. A random
request permits demand paging alone. This result never supplies the
second page or grants authority to access a different file. The pager
still has to reserve that page and validate file bounds.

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
The promotion test runs in the evaluator, JIT and native executable.
The Strata and Vesh tests use the same `persistent` region name at the
call site and in the signature. Wave 204's JIT still distinguishes those
names during specialization. The rejection cases check region identity
and use after rewind.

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

`scrub_runs` takes a list of up to 16 disjoint page ranges in any order.
The caller supplies an inspector backed by a reusable atomic. Only the
test owner needs `Alloc`. A `parallel_for` worker checks each extent and
compares it against all earlier ones. These workers see only page numbers
and the total capacity. Once all votes are in, the service uses the same
scoped `out` worker pairs to clear each range in request order. The current
Vesper native backend can schedule the inspection loop sequentially.
Rejection leaves the window intact. On timeout, use the completed run
count and total cleared bytes to identify the initialized prefix.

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

## Paged attention

[The tensor interface](../contracts/decode.ves) fixes the shape of the
grouped-query decode step, including rotation and BF16 conversion. Its
companion four-unit head makes a two-way policy proposal. This contract
is checked with Vesper's source tensor checker. The host CPU uses a
[concrete page pool](kv/src/lib.ves) for attention over already rotated
keys and queries. Each pool serves one active sequence and is exclusive
to a tenant. Different pools can proceed independently.

At most eight 16-token pages fit per pool. Each page pins eight 4 KiB
frames for eight 64-lane heads with two BF16 vectors per head and step.
Inputs must be finite with magnitude at most 1024. The CPU rounds to
nearest with ties to even and accumulates stable online softmax in f64.
Query heads 2k and 2k+1 share cached head k. Closing the sequence on
completion or cancellation clears every held frame before unpinning.

File rows and unpinned KV frames compete in the same frame table.
A pressure decision sends a victim to the ordinary reclaim queue.
The pool loses that capacity permanently. Provision a fresh pool for
more memory. The host stores page contents in a preallocated word bank.
Its frame numbers refer to pager metadata, without physical DMA access.

Run `sh scripts/test-kv.sh`. The replay includes cross-page allocation,
data reuse, invalid input, failed page expansion after pressure, correct
attention under a large change of logit and four compiler rejection tests.

## Asynchronous copying

`sh scripts/test-copier.sh` replays a [cooperative copy
channel](copier/src/lib.ves) over the nucleus command ring. Eight jobs
fit at once. Each submission moves two whole buffers into the channel.
A rejected submission gives them back. Polls advance a selected job by
at most their budget and can finish in any order. The bytes outside the
requested prefix are preserved.

An abort changes the completion route and a poll confirms the stop.
Neither buffer is returned before both invalidation acknowledgements.
Normal completion gives both buffers back. Cancellation reaps both.
Closing the channel drains all outstanding jobs, including commands with
one acknowledgement already received. In this software implementation
no worker executes outside a poll. A physical adapter would need device
drain and IOMMU evidence before supplying those acknowledgements.

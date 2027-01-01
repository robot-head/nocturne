# Vesh

Run `sh scripts/test-vesh.sh` to check job custody and cancellation.

[The Vesper job controller](src/lib.ves) is the only owner of the job's
DMA queue. An issuer belongs to one session domain. It increments the
generation without wrapping. The adapter supplies disjoint, page-aligned
queue windows and the [parent wallet](../wallet/). A spawn checks the
projected rights, the non-root directory refinement, the page budget,
the transaction epochs and the deadline before consuming a generation.
The budget limits simultaneous loans, including those awaiting fences.

A job may be suspended, resumed or handed to a session-owned service
supervisor. Ordinary completion waits for all I/O to be collected.
A deadline, a failure or explicit cancellation stops new submissions
and marks live transfers for reaping. The queue requires a matching
drain. Each outstanding loan needs a separate IOTLB invalidation and
acknowledgement. Only then can the escrow handler reap the continuation.
`Pending` returns the linear handle to the caller for the next poll.
`Settled` returns the staged epoch on success or the parent on failure.
An untrusted script never supplies a hardware drain or a fence. The
replay uses the same Nucleus metadata transitions with test completions.

The [lexical semisolate](scope/src/lib.ves) uses `linear + lifo` custody
and `@lean_notation` statement sugar. The temporary candidate is read once.
Its scratch watermark is always rewound. A result matching the session,
job, parent and staging epoch can promote the epoch into the destination
region. The destination commits its own lexical watermark. Reversing
the order of two semisolate guards is a negative compiler test.

[The Oxbow adapter](../../scripts/semisolate.py) stores actual changed
pages and publishes a validated root. It also supports previews, stacked
layers and subset commit on the host.

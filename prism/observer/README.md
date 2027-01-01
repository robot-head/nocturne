# Session observability

`sh scripts/test-observer.sh` checks the task filter, ring, logical-clock
meter, invalid clock payloads and reservation leaks. Enable each reader
on the session that owns the data.

```sh
bin/prism --sys ps-cap
bin/vesh --sys --trace -c '
  spawn search = vscan alert within 5s
  await_job search |> vrel --count
  ps-cap [@sys=supervisor]
  pulse-top [@sys=supervisor] --samples=3
  trace-span [@trace=ring] --since=0 --limit=10' </dev/null
```

The [observer](src/lib.ves) holds at most 256 committed spans.
`--since=N` excludes sequence N. A jump in sequence indicates a lost
prefix. The ring has an exclusive writer lease. Readers copy a stable
snapshot under the same lock, then run a Vesper row generator outside
the lock. Every reservation must be submitted or discarded. A full
u64 cursor closes the ring. No event has an argument field. The
`.batch` events measure generator pulls including the end of the
stream. Timestamps are monotonic nanoseconds on the local host.

The task view selects the caller's supervision domain. Job zero is
the foreground pipeline. The host budget columns count cooperative
checkpoints, peak pipeline nesting, peak privately staged page bytes
and charged cache bytes. They are logical counters. A sample reads a
live snapshot once per iteration. [The meter](../pulse-top/) updates
a moving mean of fuel with one guarded tick. The previous sample is
a copy with no retained linear handles. The realtime contract applies
only to the arithmetic kernel. This adapter does not read host process
tables or claim a sub-100 ns instrumentation cost.

The [trace policy](../../grafts/trace/) exercises Vesper linear spans.
[The XDP target](../../drivers/xdp/) exercises eBPF ring helpers in
the Vesper interpreter. These device-path replays and the Linux host
session ring have separate producers.

# Vesh

Run `sh scripts/test-vesh.sh` to check job custody and cancellation.

Use [pod checkpoints](../../pod/#resuming-a-vesh-reduction) to move a
count or sum pipeline between software nodes with its pending input.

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

## Executing scripts

Use `bin/vesh -c '...'`, `bin/vesh example.vesh`, or feed source on
standard input. The string and file forms leave stdin for the first
data source. Each pipeline can use a separate Oxbow input with `<`.
A regular file on stdin is mapped read-only. Pipes are spooled once
and shared across readers, with cancellation checks during the wait.
On Linux a TTY starts the interactive shell.

```sh
printf '10,8,14,200,3,0\n11,5,51,404,4,0\n' |
  bin/vesh -c 'vscan --metrics |>> vrel --field=@latency_us --gt=20 --project="service_id,latency_us" |>> vsort --by=latency_us --reverse'
printf 'one two one\n' |
  bin/vesh -c 'spawn j = vscan one within 10s; await_job j |> vrel --count'
```

The [Vesper parser](../syntax/) produces a checked AST including byte
spans, variable references, grants and explicit glob arguments. The
[binder](../../scripts/vesh_plan.py) projects each wallet, checks actual
field names and compiles a [Vesper effect trace](../pipeline/). A failing
check prevents execution of the whole script. The host adapter calls
native Vesper services through their declared ABI. It never invokes a
host command interpreter. A [service compiler](stream/) lowers a
closed streaming subset to a freestanding Vesper export. For example,

```sh
bin/vesh --build examples/vesh/slow.vesh -o build/slow
printf '1,3,75,200,9,0\n2,4,42,200,8,0\n' | build/slow
# {"count":1,"sum":75}
```

Use `|>` for typed streams, `|>>` for tiled tables and `|~>` for a
printable UTF-8 boundary. `!>` consumes the previous result and sends
an empty diagnostic table on success or one redacted record on failure.
A diagnostic route discards failed pipeline edits. A type error is
reported before the diagnostic pipeline can run. `fork { a => vscan x,
b => vscan y } join concat` concatenates equal schemas in source order.
Use `join pair |>> vrel --join=line` for a two-table equijoin. A job or
fork result, buffered transaction and explicit table-to-byte conversion
each have a 64 MiB host budget. Ordinary table pipes iterate over pages.
The host worker pool uses cooperative checkpoints and joins cancelled
workers before releasing their pages. The separate linear controller
above handles device queues in Vesper.

### Linux tools

Grant a single [pinned devbox](../../atelier/linux/) with
`--devbox PROJECT STORE KERNEL`. Add `--devbox-stage2` to run the pinned
kernel under the [Nocturne monitor](../../nucleus/hv/). This delegates the wallet's DEVBOX
bit (8192). It grants no Astral install, activation or rollback
authority. The same option is available on `bin/vesperglass`.

~~~sh
printf 'WARN one\nok\nWARN two\n' |
  bin/vesh --devbox demo/project demo/linux-store demo/bzImage --machine \
    -c 'vscan WARN |~> crucible exec -- /bin/busybox cat |>> vrel --count'
~~~

The result is `{"count":2}`. A single literal `--` separates the
subcommand from the guest argv. Keep each argument in its own Vesh
word. Quote options containing `=`. Secret values and glob expansion
cannot cross this interface. Redacted history keeps only the command
shape. Tab completion never runs guest code.

Use `|~>` to serialize the preceding table as newline-delimited JSON,
or supply printable UTF-8 bytes on stdin. The guest sees up to 1 MiB.
A following `|>>` checks UTF-8 and turns each output line into a typed
row with one-based `line`, zero-based byte `offset` and `text`. A final
Linux stage returns checked text. Use `!>` for structured errors.
Control bytes that could modify the terminal are rejected.

The Linux command has no directory grant by default. With an explicit
Vesh binding such as `crucible [@cwd=cwd] exec -- /bin/busybox ls`,
the guest gets a private copy of that non-root Oxbow directory.
Vesh cannot publish changes from this copy. For publication, use
the [Crucible CLI](../../atelier/linux/#editing-an-oxbow-project).
Ctrl+C and job deadlines interrupt the emulator via a separate control
path. A failed or cancelled stage cannot publish a redirected file.

### Suspending a command in GlassTerm

Ctrl+Z sends a suspend request on the [Chorus control lane](../control/).
A second Ctrl+Z resumes the job. The command and its joined workers
park at checkpoints after the matching receipt. The prompt shows
**Pausing** until a worker parks. In-flight calls can finish, including
an atomic publication that has already started. A paused job still
consumes its wall-clock deadline. Window resizing stays available.

Ctrl+C wakes paused workers and interrupts an outstanding `await_job`.
Vesh waits for those workers to stop before releasing uncommitted
Oxbow layers. Each `adopt_daemon` transfers its worker to the session
supervisor, outside the foreground pause. Closing the session reaps
these workers too. Run `python3 scripts/test_glass_jobs.py` to check
receipts, cancellation, deadline expiry and rollback.

### Directory grants and rollback

```sh
bin/oxbow example.oxbow new --blocks 128
bin/oxbow example.oxbow mkdir work
printf 'Vesper\n' | bin/oxbow example.oxbow put work/hello
bin/vesh --image example.oxbow --cwd work --write --unlink -c '
  try --preview draft { cp-ref [@cwd=cwd] hello clone }
  try --stack draft next { xmv [@cwd=cwd] clone second }
  commit next
  diff draft
  commit draft
  walk [@cwd=cwd] |> vrel --sum=size'
```

The initial directory must be a non-root Oxbow directory. `--write`
enables creation and truncation. Add `--unlink` to authorize removals
and moves. A named subdirectory such as `let cap src = path"logs"` binds
an inode in the current mount. `walk [@cwd=src]` receives just lookup
and read access. Use two separate grants for a copy between directories,
for example `cp-ref [@cwd=src,@dir(+lookup,+create)=dst] a b`.
A writer followed by a read in an independently granted subtree can
overlap the reader. The reader's result waits for the first commit.

Each successful `try { ... }` publishes one root. A failure rolls
back private pages before running an optional `on_fail { ... }` block.
Use `commit draft 0 2` to select changed directory slots from the
diff or `discard draft` to abandon the layer. Retained previews end
with the session. A direct `unlink` or `scrub` returns a generation
for `undo GENERATION`. Undo needs a full directory grant and an intact,
immediately preceding, deletion-only epoch within that grant. It
restores fresh identities under the same names and permissions.
Scrubbing does not erase a journaled copy or any earlier snapshot.

Run `sh scripts/test-pipeline.sh` for the planner, execution, terminal
and subprocess tests.

### Redacted history

`history` displays the checked program structure including its own
invocation. Names, grants, variable bindings, URLs, argument values
and redirection targets never enter the log. The serializer accepts
a lowered program and emits only words from a closed vocabulary.
Neither a parsing failure nor an incomplete input creates a record.

History defaults to session memory. An explicit `--history FILE` enables
persistence in a private file owned by the current account. Every update
merges the current [workspace graph](../workspace/) while holding the
directory lock and atomically replaces the file. Replicas must share
the document ID. Concurrent histories merge in deterministic order
and imported atoms pass the same vocabulary check. The displayed lines
are for review, with no replay or shell-evaluation operation.

#### Synchronizing history

Use two private file names in directories you control. This hosted
example starts a second Vesh process to represent another device.

~~~sh
bin/vesh --history laptop.events -c 'vscan star' </dev/null
bin/vesh --sync-history laptop.events desktop.events
bin/vesh --history laptop.events -c 'vwire --format=hex' </dev/null
bin/vesh --history desktop.events -c 'sysinfo' >/dev/null
bin/vesh --sync-history laptop.events desktop.events
cmp laptop.events desktop.events
~~~

The local file must exist. The receiver seeds a missing peer file with
the same document ID. An existing peer must already belong to that
history. Two independently initialized logs have different IDs and are
refused. Use `bin/vesh --history laptop.events -c history` to display
the merged entries. That command adds another local entry.

For another machine, pass an authenticated binary transport after
`--via`. The command runs as an argument vector without a local shell.
For example, with a preconfigured SSH host called `desktop` and Nocturne
installed on that machine, use

~~~sh
bin/vesh --sync-history laptop.events --via ssh -T desktop /opt/nocturne/bin/vesh --sync-history desktop.events --receive
~~~

Each side reads only its own configured path. The [Vesper decoder](history/)
accepts one bounded, insertion-only VESH1 graph per message. The
[Chorus exchange](../rendezvous/) carries offer and receipt IDs. The
[adapter](../../scripts/history_sync.py) binds the reply to the complete
offer with a BLAKE3 digest and a fresh channel. The transport must provide
privacy and peer authentication. The graph reveals the order and shape
of commands even when all values are redacted.

The receiver persists the union before sending its reply. If the link
fails, rerun the same command. Identical events merge once. A local edit
made during transfer survives the merge and travels on the next sync.
Both sides send full graphs with a limit of 64 MiB each. No background
synchronization runs.

### Tab and live samples

Press Tab or use `bin/vesh --complete 'vscan --metrics |>> vsort --by=@'`.
The preceding layout and current rights select an admissible subset
of the Prism catalogue. A sort offers visible unsigned fields. A
projection can also include text. The predictor refuses a new directory
binding or a prefix over 2048 bytes. It dispatches no command and never
reads a directory for completion.

After displaying a table, the interactive host caches up to 64 numeric
rows from the last page. Pressing Tab after a complete `vrel` predicate
on that schema can show how many sampled rows match. The Vesper
[preview functions](../preview/) check the 2048-unit fuel contract.
The native-library adapter uses eight groups of eight scalar comparisons,
each group checked against 256 fuel. The executable replay compares those
masks to the graded recursive functions. Host parsing and prompt latency
are measured separately from those Vesper operation bounds.

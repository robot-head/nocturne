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

## Local and shared state

The [software provider](../scripts/pod_storage.py) creates one exclusive
Oxbow queue volume and two to eight node-local Oxbow volumes. Only the
queue contains the ordered group records and the identities of the node
volumes. Up to eight groups can share a queue. A 16-page image spans two
private files. Its BLAKE3 digest is checked on every load and the provider
reopens the target volume to verify a write before acknowledging it.

An independently synced head file records the last acknowledged queue
generation. After a crash the mount accepts that exact queue or its single
linked successor and refuses older or unrelated records. This detects
rollback of the queue alone. Integrity relies on the supervisor owning the
directory and retaining the head. Restoring the entire directory to an
earlier backup is outside the failure model. The host uses a file lock
and synchronous I/O in place of hardware coherence and persist barriers.

## Operating the pod

The directory is the supervisor's private state. Use a fresh path and
one to sixteen whole 4 KiB pages as input. The CLI grants pod access
to that directory and grants supervisor operations only with `--admin`.

~~~sh
bin/pod my-pod --admin new --nodes 3
lease=$(bin/pod my-pod --admin create 42 1 <pages.bin)
lease=$(bin/pod my-pod replicate "$lease" 3 --window hdm)
lease=$(bin/pod my-pod move "$lease" 2)
bin/pod my-pod read "$lease" >restored.bin
bin/pod my-pod --admin inspect 42
~~~

Each save, move or replication consumes the previous lease. Leases name
the fabric, group, owner and epoch. The numbers are freshness checks.
The trusted caller supplies the pod capability. An attempted transfer
suspends both owners until the ledger records a single result. The
supervisor can recover it after a failed command.

~~~sh
bin/pod my-pod move "$lease" 1 --cut lost-reply
lease=$(bin/pod my-pod --admin recover 42)
bin/pod my-pod --admin revoke 42
bin/pod my-pod --admin collect
~~~

A simulated interruption exits with status 3. At `synced`, the target
has verified private bytes but the shared persist record is still absent.
Recovery then returns the origin with a new epoch. At `persisted` and
later the move completes on the target. Replication retains the original
owner. The final acknowledgement goes through the projected pod session.

The [provider](../scripts/pod.py) accepts a software retirement only
after the RNIC call has returned or its entire process has exited and a
new exclusive mount has succeeded. A live provider error leaves the
range quarantined. A physical fabric would need independently verified
remote invalidation, drain and hart receipts. The suite exercises all
ten interruption points, including abrupt process exits without cleanup.

## Resuming a Vesh reduction

A [Vesh pipe](pipe/) carries the compiled numeric reduction, scanner,
aggregates and unconsumed input in one pod image. The provider accepts
the same closed count and sum pipelines as the guest service. A worker
can resume from the image on another node without the source script.

```sh
bin/pod my-pod --admin new --nodes 3
lease=$(bin/pod my-pod --admin pipe-open 55 1 --service examples/vesh/slow.vesh)
lease=$(printf '1,2,80,4,5,6\r\n2,3,50,4,5,6' |
    bin/pod my-pod pipe-stage "$lease" --offset 0 --rows 0 --final)
lease=$(bin/pod my-pod move "$lease" 2 --window hdm)
lease=$(bin/pod my-pod pipe-step "$lease")
bin/pod my-pod pipe-status "$lease"
```

The example returns two selected rows with a sum of 130. Each
`pipe-stage` takes up to eight 4 KiB pages from stdin. Use
`pipe-open --capacity N` for smaller windows. When the status is
`staged`, run `pipe-step` once per page and retain each new lease.
At `ready`, send more bytes at the reported `offset` and `rows`.
The row count includes rows rejected by filters. Supply `--final`
on the last window, which may be empty. Only `closed` exposes a
result. A malformed page leaves the staged data intact.

After interruption, run `bin/pod my-pod --admin recover 55` and check
`pipe-status` with the returned lease. An uncommitted step can be
retried. A committed step already includes the new scanner state and
the shortened tail, even if the caller lost the reply. The supervisor
is trusted to supply the right input at each offset and to protect its
raw page grants. The service digest identifies the numeric plan. It
does not authenticate the sender or prevent deliberate raw rewrites.

## Moving a running task

The [word task interpreter](cpu/) can suspend between RV64 instructions.
Code is read-only. Registers, execution status, the result word and
the private stack occupy a separate 4 KiB page. The software profile
accepts the integer operations, aligned stack loads and stores, branches
and jumps used by the supplied Vesper program. It captures the verified
entry point's one eight-byte output and exit locally. Other system calls,
misaligned memory, unsupported instructions and invalid PCs trap.

~~~sh
job=$(bin/pod my-pod --admin start 73 1 <pod/examples/sum.ves)
job=$(bin/pod my-pod step "$job" --budget 24 | python3 -c 'import json,sys; print(json.load(sys.stdin)["lease"])')
job=$(bin/pod my-pod move "$job" 2)
bin/pod my-pod record "$job" task.ncr --budget 1024 <pod/examples/sum.ves
~~~

`start` invokes Vesper's verified RV64 code generator on a standalone
source. `step` takes up to 65,536 instructions. `record` takes up to
1,024 and writes a new private Chronicle trace plus its root in the
JSON result. Tick one is the starting context. Each following write
contains all changes from one instruction. An assertion marks a trap.
The test compares the result with user-mode QEMU and checks the entire
final state against an uninterrupted run. A raw page import has no code
provenance. Every task runs as interpreted data under the same bounds.

## Inspecting the handoff

For an explicit recording, supply `--trace` to `move` or `replicate`.
It creates a private file exclusively and prints the BLAKE3 root to
stderr. Protect both the trace and its independently retained root.
A trace **contains private pages**, including on a failed transfer.
The service requires the trace capability in addition to pod access.

~~~sh
bin/pod my-pod move "$lease" 2 --trace send.ncr
bin/pod send.ncr audit "$root"
~~~

[Replay](../scripts/pod_trace.py) checks sender, receiver, full sequence,
page bytes and each state transition through the Vesper ledger. Replay
has no reference to a live pod. Interrupted logs describe the last
recorded boundary. They cannot authorize recovery or synthesize a missing
receipt. Open the recording with Chronicle against `pod/ledger/src/lib.ves`.
On successful delivery the DMA event places the target's private bytes at
debug offset zero.

## Bounded reconciliation

After an interrupted handoff, inspect the queue, spend one write, then
finish any remaining work. Only the pod supervisor can issue these calls.

~~~sh
bin/pod my-pod --admin reconcile --ticks 0
bin/pod my-pod --admin reconcile --ticks 1
bin/pod my-pod --admin reconcile --ticks 40
~~~

A zero budget is a read. Each positive tick permits one durable change.
The result reports the observed queue generation, target generation,
remaining work and ordered group ids serviced. The scheduler selects the
largest remaining count and breaks ties by group id. It can safely restart
after every tick. It takes at most five successful writes per interrupted
group to invalidate a provider window, drain it, acknowledge both
translations and finish. A successful persist permits promotion. A
missing persist retains the previous image. Revocation overrides either
decision. A live operation, unreadable image or failed barrier stops
progress. A timeout grants no additional rights.

The [Vesper clock](../services/reconcile/src/lib.ves) carries only
copyable counts. A [separate native entry](clock/src/lib.ves) asks it
how many repairs fit in the tick budget. The [ledger](ledger/src/lib.ves)
checks that all outstanding repairs fit the durable sequence range and
computes the same bound independently. The supervisor must see the two
results agree before the first repair. This keeps the clock binder out
of the package that imports Nucleus window custody on Wave 204.

The [Lean model](../proofs/Reconcile.lean)
proves saturation, split horizons, bounded work and termination for every
schedule of successful repairs with no new work. It abstracts the
provider fences and uses the number of outstanding acknowledgements.
It assumes durable writes and a conforming provider. It cannot ensure
that a faulty device eventually responds. The ledger tests check the
rank change against the actual bitmap at each reachable transition.
Use the environment from scripts/test-certified.sh to replay all 18
theorems with Vesper's Lean auditor, followed by the separate Logos
kernel and its 42 controls.

~~~sh
PYTHONPATH=scripts python3 -m unittest test_proof_closure.ExternalReplay.test_reconcile
~~~

## Concurrent ownership history

`python3 scripts/test_pod_tempest.py` records the invocation and response
of each ownership operation on one key and replays the history with
`vesper tempest check register`. Two callers race for a lease. One
succeeds. Two interrupted moves lose their replies at distinct durability
boundaries. Each is recorded as an indeterminate outcome. Reads after
reopening and reconciling constrain which writes could have taken effect.
The test separately compares the page contents. It requires Tempest to
reject a control history with a stale read after the last confirmed move.
The register check covers observed histories, without assuming a fixed
winner or proving correctness for all schedules.

# Graded policies

Run `sh scripts/test-grafts.sh`. The [entry gate](src/lib.ves) charges a
nonzero operation under a task's remaining budget. It permits a local ASID
change, keeps remote NUMA topology intact and saturates telemetry counters.
The hygienic guard raises a local error before mutating any field. Callers
observe an ordinary result. Tests check overlap rejection and a charge
that would wrap the largest possible tick budget.

[Resource contracts](src/grades.ves) cover a bounded age scan and a
branch-free equality mask. The public scan caps untrusted counts at twelve
and the shorter of that count and the input length. The checker bills at
most 61 source fuel units and 13 recursive levels. The selection operation
has an exact source cost of ten. These checks alone establish neither
hardware timing nor message authentication.

[Realtime fusion](realtime/src/lib.ves) is a scalar kernel with saturating
addition, work and span ceilings of five, a 2 KiB native stack budget and
a 1 ms requested period. The build runs Vesper's native realtime check.
The suite independently lowers each of five grades and requires E1594.
Scheduling deadlines and the cost of unrelated interrupt work remain the
responsibility of the board.

[Policy grafts](src/policy.ves) accept a per-invocation grant. The scheduler
requests one decision. A grouped cache and fault request reserves one unit
per decision, in order. A refusal, bad domain, exhausted grant, stale epoch
or ineligible slot selects the baseline through a local failure handler.
An empty or malformed baseline declines the whole operation. The caller
owns the eligible set and grants. [Run queues](src/scheduler.ves) derive
that set from task state and CPU affinity, then charge only remaining
ticks. Round robin supplies the baseline and deadlines break priority
ties by queue order. Each mutation expires all proposals for that queue.

The [trace sink](trace/src/lib.ves) closes each linear span and retains
the last 32 sequence numbers with a fixed set of kinds and error codes.
It drops attributes other than a redaction marker. The replay checks
sequences after wraparound, private selector redaction and the compiler's
rejection of a forgotten close. The JIT and native executable run the
trace replay. The bootstrap evaluator declines the built-in Trace walk.

## Online policy feedback

Run `sh scripts/test-tuner.sh`. A [controller](tuner/src/lib.ves) trains
on one owner's completed observation windows. It samples both strategies,
then favors the higher exponentially weighted reward and explores the
alternative once every sixteen windows. It ignores fallback and stale
feedback. The pager or scheduler supplies its own grants and measurements.
Use a separate controller for each queue or table.

Reward is the weighted natural log of one plus nonnegative extra hits,
less an exponential penalty for tail latency. The latency input is in
microseconds and the penalty saturates at 4 ms. Allowed weights are powers
of two from 0.5 to 16, so multiplying the gain by the weight is exact.
The wire result carries the IEEE-754 binary64 bits. Nonfinite measurements
and negative latency fail without a training update.

Vesper's implicit math helpers lack the effect declaration required by
the native compiler. [These two functions](tuner/src/math.ves) use the
same prelude algorithms with explicit `DetFloat` and wrapping operators.
See [the source notice](tuner/NOTICE). The native verifier and evaluator
run a 65-point comparison per function and an exploration replay. These
checks make no claim about workload speedups.

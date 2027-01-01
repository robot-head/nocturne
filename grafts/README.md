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

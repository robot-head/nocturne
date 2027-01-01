#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package grafts
replay_package tests/grafts
reject tests/negative/aliased_metrics.ves E0301

# The bootstrap evaluator declines the prelude's Trace handler.
"$vesper" check grafts/trace --json
"$vesper" lint grafts/trace --json > "$scratch/grafts.json"
python3 scripts/check_trace.py "$scratch/grafts.json" "$scratch/redaction"
check_package "$scratch/redaction"
check_package tests/trace
test "$("$vesper" jit tests/trace)" = 42
native_package tests/trace
echo "replayed redaction in JIT and native executable"
reject tests/negative/unclosed_span.ves E0302

# Realtime code generation runs the native backend's post-emission verifier.
# The JIT in bootstrap-4 declines Realtime, even for a scalar add.
check_package grafts/realtime
check_package tests/realtime
test "$("$vesper" run tests/realtime)" = 42
native_package tests/realtime
echo "replayed realtime fusion through the evaluator and native verifier"

# Lower one bound at a time on the actual positive sources. The unchanged
# implementation must be rejected specifically as an invalid resource grade.
understate() {
    sed "$2" "$1" > "$scratch/$3.ves"
    if cmp -s "$1" "$scratch/$3.ves"; then
        echo "grade declaration for $3 changed, update its control" >&2
        exit 1
    fi
    reject "$scratch/$3.ves" E1594
}
understate grafts/src/grades.ves 's/5 \* probes/4 * probes/' fuel
understate grafts/src/grades.ves 's/Stack @<= probes + 1/Stack @<= probes/' stack
understate grafts/src/grades.ves 's/ConstTime @== 10/ConstTime @== 9/' constant
understate grafts/realtime/src/lib.ves 's/(5, 5)/(5, 4)/' span
understate grafts/realtime/src/lib.ves 's/(5, 5)/(4, 5)/' work

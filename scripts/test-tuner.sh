#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package grafts/tuner
check_package tests/tuner
reject tests/negative/denorm_tuner.ves E0732
# Vesper's JIT declines verified floating-point capabilities. The
# evaluator and post-emission verifier exercise the same corpus.
test "$("$vesper" run tests/tuner)" = 42
python3 scripts/native_replay.py tests/tuner
echo "verified deterministic policy scoring, exploration and stale feedback rejection"
check_package grafts/dispatch
check_package tests/dispatch
test "$("$vesper" run tests/dispatch)" = 42
python3 scripts/native_replay.py tests/dispatch

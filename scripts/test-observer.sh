#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package prism/observer
check_package tests/observer
test "$("$vesper" jit tests/observer)" = 42
native_package tests/observer
cp -R prism/observer "$scratch/forgot"
sed -i 's/^ *discard(sink slot)$/                0/' "$scratch/forgot/src/lib.ves"
reject "$scratch/forgot" E0309
check_package prism/pulse-top
check_package prism/pulse-top/bridge
check_package tests/pulse-top
test "$("$vesper" run tests/pulse-top)" = 42
native_package tests/pulse-top
reject tests/negative/clock_token.ves E1598
python3 scripts/test_observer.py

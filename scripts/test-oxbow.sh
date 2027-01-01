#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh

check_package services/oxbow
# The evaluator declines borrowed push generators.
check_package tests/journal
test "$("$vesper" jit tests/journal)" = 42
native_package tests/journal
reject tests/negative/borrowed_yield.ves E0320
echo "checked extent validation, nonoverlapping staging and phased NVMe completion batches"

check_package services/oxbow/volume
check_package tests/volume
test "$("$vesper" jit tests/volume)" = 42
native_package tests/volume
echo "checked CRC-32C, inode continuity, copy-on-write updates and failed-edit atomicity"
check_package services/oxbow/recovery
check_package services/oxbow/inspect
check_package tests/recovery
test "$("$vesper" jit tests/recovery)" = 42
native_package tests/recovery
python3 scripts/test_recovery.py
python3 scripts/test_oxbow.py
image="$scratch/sandbox.oxbow"
test "$(bin/oxbow "$image" --volume 10 new --blocks 32)" = 10
test "$(bin/oxbow "$image" mkdir apps)" = 2
test "$(printf 'test' | bin/oxbow "$image" put apps/entry)" = 3
test "$(bin/oxbow "$image" rename apps/entry apps/new)" = 4
test "$(bin/oxbow "$image" checkpoint)" = 4
test "$(bin/oxbow "$image" --volume 10 get apps/new)" = test
test "$(bin/oxbow "$image" remove apps/new)" = 5
test "$(bin/oxbow "$image" list apps)" = '[]'
bin/oxbow "$image" --volume 10 verify | python3 -c '
import json, sys
report = json.load(sys.stdin)
assert report["generation"] == 5 and report["checkpoint"] == 4
assert report["retire_slots"] == [] and report["volume"] == 10'
python3 scripts/test_semisolate.py

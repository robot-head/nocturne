#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package prism
check_package prism/bridge
replay_package tests/prism
mkdir -p "$scratch/tests/invalid/src"
ln -s "$root/prism" "$scratch/prism"
ln -s "$root/services" "$scratch/services"
cp tests/prism/Loom.toml "$scratch/tests/invalid/"
cp tests/negative/thread_cap.ves "$scratch/tests/invalid/src/lib.ves"
reject "$scratch/tests/invalid" E1599
reject tests/prism-budget E0401
python3 scripts/test_schema.py
python3 scripts/prism_schema.py "$scratch/targets"
for target in "$scratch"/targets/*/; do
    "$vesper" fmt "$target"
    check_impl_package "${target%/}"
done
python3 scripts/test_schema.py "$scratch/targets"
python3 scripts/test_schema.py --replay "$scratch/targets"
"$vesper" fmt "$scratch/targets/replay"
check_package "$scratch/targets/replay"
native_package "$scratch/targets/replay"
"${VESPER_LEAN:-lean}" "$scratch/targets/Prism.lean"
check_package prism/files
check_package prism/erase
check_package tests/entries
test "$("$vesper" jit tests/entries)" = 42
native_package tests/entries
python3 scripts/test_files.py
check_package prism/columns
replay_package tests/columns
python3 scripts/test_columns.py
check_package prism/literal
replay_package tests/literal
check_package prism/endpoint
replay_package tests/prism-endpoint
check_package prism/scan
replay_package tests/scan
python3 scripts/test_scan.py
check_impl_package prism/order
check_package prism/order/bridge
check_package tests/order
# The stage2 JIT declines this region-backed tournament.
test "$("$vesper" run tests/order)" = 42
native_package tests/order
reject tests/mixed-run E0200
grep -q 'DescRun.*AscRun' "$scratch/diagnostics"
python3 scripts/test_order.py
check_package prism/wire
replay_package tests/wire
python3 scripts/test_wire.py
check_package prism/relation
replay_package tests/relation
python3 scripts/test_relation.py

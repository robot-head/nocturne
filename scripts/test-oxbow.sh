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

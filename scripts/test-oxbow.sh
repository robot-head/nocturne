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

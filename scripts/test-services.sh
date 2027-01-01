#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh

check_package services
replay_package tests/services
replay_package tests/vma
# The package evaluator cannot scope the two region type parameters.
# Test cross-region promotion under the native package backend.
check_package services/strata
check_package tests/strata
native_package tests/strata
reject tests/negative/region_crossing.ves E0792
reject tests/negative/stale_region.ves E0796
echo "validated scoped resolution, promotion and watermark rollback"

# Exercise the real tile vector code and lazy forcing backend with a
# constrained stack. The JIT cannot lower these scalable vector loads.
check_package services/frames
check_package tests/frames
"$vesper" build tests/frames --simple -o "$scratch/frame-daemon"
status=0
(ulimit -s 512 && "$scratch/frame-daemon") || status=$?
test "$status" = 42
echo "validated SIMD aging, writeback and 65,537 extents on a 512 KiB stack"

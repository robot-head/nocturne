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

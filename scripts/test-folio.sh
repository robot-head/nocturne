#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package folio/metrics
check_package folio/summary
check_package tests/rope-metrics
native_package tests/rope-metrics
python3 scripts/test_folio_metrics.py
python3 scripts/test_sumtree.py

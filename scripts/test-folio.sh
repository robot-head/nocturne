#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package folio/metrics
check_package folio/page
replay_package tests/folio-page
python3 scripts/test_folio_page.py
check_hole_package folio/summary
check_hole_package tests/rope-metrics
native_package tests/rope-metrics
python3 scripts/test_folio_metrics.py
python3 scripts/test_sumtree.py
check_hole_package folio/nodes
check_hole_package tests/rope-nodes
execute_package tests/rope-nodes
python3 scripts/test_folio_view.py
python3 scripts/test_folio.py

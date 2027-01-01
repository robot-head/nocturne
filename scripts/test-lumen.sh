#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
sh scripts/vesper-source.sh
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package lumen/origin
replay_package tests/origin
reject tests/reused-origin E0303
check_package lumen/capsule
replay_package tests/capsule
reject tests/foreign-origin E1596
check_package lumen/gate
python3 scripts/test_lumen_origin.py
python3 scripts/test_lumen_network.py
check_package lumen/dom
replay_package tests/dom
reject tests/dom-escape E0792
reject tests/dom-socket E0700
reject tests/dom-files E0700
check_package lumen/renderer
python3 scripts/test_lumen_dom.py
check_package lumen/html
replay_package tests/html
python3 scripts/test_lumen_html.py
check_package lumen/style
check_package tests/style
native_package tests/style
check_package lumen/cascade
check_package tests/cascade
native_package tests/cascade
python3 scripts/test_lumen_style.py
python3 scripts/test_lumen_css.py

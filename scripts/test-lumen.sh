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

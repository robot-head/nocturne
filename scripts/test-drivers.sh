#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package nucleus/display
replay_package tests/display
check_package drivers/transport
replay_package tests/block-bus
check_package drivers
replay_package tests/drivers
check_package astral/loader
check_package drivers/phy
python3 scripts/phy.py test

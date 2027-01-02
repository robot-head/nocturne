#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package nucleus/firmware
replay_package tests/firmware
python3 scripts/test_firmware.py
python3 scripts/test_vtd.py
check_package nucleus/pcie
replay_package tests/pcie
python3 scripts/test_pcie.py
check_package nucleus/apple
replay_package tests/apple
python3 scripts/test_apple.py

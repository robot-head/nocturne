#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package services/vesh/console
check_package services/vesh/worker
python3 scripts/test_boot_abi.py
python3 scripts/test_guest_disk.py
bin/nocturne test

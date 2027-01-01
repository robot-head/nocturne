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
bin/nocturne test -o "$scratch/console" --archive "$scratch/console.zip"
python3 scripts/test_console_bundle.py "$scratch/console.zip"
python3 scripts/test_machine_image.py "$scratch/console"
if test "${NOCTURNE_MACHINE_REPLAY:-0}" = 1; then
    if test -z "${VESPER_LOGOS42:-}"; then
        VESPER_LOGOS42=$(python3 scripts/build-logos.py)
        export VESPER_LOGOS42
    fi
    python3 scripts/test_astral_machine.py "$scratch/console"
fi

#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package nucleus/ports
python3 scripts/ports.py test aarch64
python3 scripts/apple_boot.py
python3 scripts/ports.py test x86_64
if [ -n "${BOCHS:-}" ]; then
    python3 scripts/test_bochs_boot.py
fi

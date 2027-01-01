#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
sh scripts/vesper-source.sh
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_impl_package services/rendezvous
check_package tests/rendezvous
native_package tests/rendezvous
check_package services/control
check_package tests/control
native_package tests/control
reject tests/drop-control E0302
echo "checked Chorus projections and linear Conduit control transactions"
python3 scripts/test_conduit.py

#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
sh scripts/vesper-source.sh
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package services/pulse
check_package tests/pulse
check_package tests/scatter
# Pulse::scope needs the native worker runtime.
native_package tests/pulse
native_package tests/scatter
reject tests/shared-worker E0307
echo "checked scoped page initialization, cancellation and worker isolation"

#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package vesperglass
replay_package tests/glass
reject tests/duplicate-view E0303
reject tests/private-view E0112
check_package vesperglass/seat
replay_package tests/seat

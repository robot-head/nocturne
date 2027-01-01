#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
sh scripts/vesper-source.sh
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package prism/archive
replay_package tests/archive
python3 scripts/test_lz4page.py
check_package astral/digest
replay_package tests/digest
python3 scripts/test_castore_hash.py
check_package astral/index
replay_package tests/index
python3 scripts/test_castore.py
python3 scripts/test_archive.py

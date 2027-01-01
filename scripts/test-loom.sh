#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
sh scripts/vesper-source.sh
python3 scripts/test_loom.py
python3 scripts/loom.py --sbom "$scratch/nocturne.cdx.json"

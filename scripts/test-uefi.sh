#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
bin/nocturne build x86_64 --uefi --output "$scratch/images" --archive "$scratch/nocturne-uefi.zip"
python3 scripts/test_uefi.py "$scratch/nocturne-uefi.zip"

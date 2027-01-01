#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package prism/vault
replay_package tests/vault
cp -R prism/vault "$scratch/wrong"
sed -i 's/ConstTime @== 12/ConstTime @== 11/' "$scratch/wrong/src/lib.ves"
reject "$scratch/wrong" E1594
python3 scripts/test_vault.py

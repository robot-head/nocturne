#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package services/copier
replay_package tests/copier

mkdir -p "$scratch/tests/copier/src"
ln -s "$root/services" "$scratch/services"
ln -s "$root/nucleus" "$scratch/nucleus"
cp tests/copier/Loom.toml "$scratch/tests/copier"
cp tests/negative/leak_channel.ves "$scratch/tests/copier/src/lib.ves"
reject "$scratch/tests/copier" E0302
cp tests/negative/copy_after_submit.ves "$scratch/tests/copier/src/lib.ves"
reject "$scratch/tests/copier" E0303

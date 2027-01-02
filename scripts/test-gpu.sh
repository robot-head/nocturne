#!/bin/sh
# Exercise the same private DMA and cancellation paths as the user driver.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package drivers/gpu
reject tests/abandon-gpu E0302
mkdir -p "$scratch/drivers"
cp -R drivers/gpu "$scratch/drivers/"
ln -s "$root/drivers/apple_agx_dcp" "$scratch/drivers/apple_agx_dcp"
ln -s "$root/drivers/rtkit" "$scratch/drivers/rtkit"
ln -s "$root/drivers/nv_ad102" "$scratch/drivers/nv_ad102"
ln -s "$root/nucleus" "$scratch/nucleus"
cat tests/gpu.ves >> "$scratch/drivers/gpu/src/lib.ves"
replay_package "$scratch/drivers/gpu"

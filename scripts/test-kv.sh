#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
# Vesper has a separate source checker for the tensor and KV prelude.
"$vesper" check contracts/decode.ves --json
sed 's/\[16, 64\]/[15, 64]/g' contracts/decode.ves > "$scratch/heads.ves"
sed 's/Tensor::to_bf16(value)/value/' contracts/decode.ves > "$scratch/precision.ves"
sed '/KvCachePool::release_sequence/d' contracts/decode.ves > "$scratch/sequence.ves"
reject "$scratch/heads.ves" E0765
reject "$scratch/precision.ves" E0766
reject "$scratch/sequence.ves" E0302

check_package services/kv
check_package tests/kv
python3 scripts/native_replay.py tests/kv
# Check custody in the concrete backend as well.
mkdir -p "$scratch/tests/kv/src"
ln -s "$root/services" "$scratch/services"
ln -s "$root/grafts" "$scratch/grafts"
cp tests/kv/Loom.toml "$scratch/tests/kv/"
cp tests/negative/kv_leak.ves "$scratch/tests/kv/src/lib.ves"
reject "$scratch/tests/kv" E0302
echo "validated BF16 grouping, page exhaustion, pin safety, scrubbing and cancellation"

#!/bin/sh
# Replay Nocturne's allocation-free custody transitions under the real Vesper CLI.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM

. scripts/vesper.sh

check_package nucleus
check_package nucleus/tests/public-api
check_package tests/extent
test "$("$vesper" run tests/extent)" = 42
replay_package tests/donation
check_package tests/lineage
python3 scripts/test_lineage.py
replay_package tests/mmu
replay_package tests/boot
check_package nucleus/dispatcher
replay_package tests/dispatcher
replay_package tests/arch
replay_package tests/overlay
reject tests/reversed-overlay E0315
replay_package tests/dma
python3 scripts/test_doorbell.py

# Use the real package manifest and sibling modules. A loose .ves file can
# miss the capability ceiling and only get syntax lint for pinned guards.
fixture() {
    mkdir -p "$scratch/$1"
    cp nucleus/Loom.toml "$scratch/$1/"
    cp -R nucleus/src "$scratch/$1/"
    cat "$2" >> "$scratch/$1/src/lib.ves"
}

cat tests/cdt.ves tests/dma.ves tests/translation.ves tests/replay.ves > "$scratch/replay.ves"
fixture replay "$scratch/replay.ves"
replay_package "$scratch/replay"

# Replay the 16 KiB and streaming-state transitions with the same
# private pool destructors, outside the DMA fission entry point.
sed '/^fn test_invalid_boot_extent_and_rights(/,$d' tests/replay.ves > "$scratch/quads.ves"
cat tests/quads.ves >> "$scratch/quads.ves"
fixture quads "$scratch/quads.ves"
replay_package "$scratch/quads"

# Keep one DMA fission site per replay. Exercise normal completion and
# reset through the same linear function with a freshly allocated frame.
{
    sed '/^fn test_invalid_boot_extent_and_rights(/,$d' tests/replay.ves
    sed -n '/^fn no_quad(/,/^}/p' tests/quads.ves
    cat tests/dma16k.ves
} > "$scratch/quad-dma.ves"
fixture quad-dma "$scratch/quad-dma.ves"
replay_package "$scratch/quad-dma"

# Only this test harness constructs the atomic counter. The production
# kernel takes a borrowed counter and still has an empty ceiling.
{
    cat tests/cdt.ves tests/dma.ves tests/translation.ves
    sed '/^pub fn main(/,$d' tests/replay.ves
    cat tests/rdma.ves
} > "$scratch/rdma.ves"
fixture rdma "$scratch/rdma.ves"
sed 's/^capability_ceiling = .*/capability_ceiling = ["Alloc"]/' nucleus/Loom.toml > "$scratch/rdma/Loom.toml"
replay_package "$scratch/rdma"

for name in forget_frame forget_frame16k duplicate_frame forget_shootdown forget_window forget_rdma_reap forget_doorbell forget_fence forget_dma forget_dma16k early_dma reversed_irq reversed_za; do
    fixture "$name" "tests/negative/$name.ves"
    case "$name" in
        duplicate_frame|early_dma) code=E0303 ;;
        reversed_irq|reversed_za) code=E0315 ;;
        *) code=E0302 ;;
    esac
    reject "$scratch/$name" "$code"
done
reject tests/private-rejection E0112
echo "Nocturne nucleus transition and rejection controls passed."

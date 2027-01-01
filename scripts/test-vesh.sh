#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package services/vesh
replay_package tests/vesh
mkdir -p "$scratch/tests"
ln -s "$root/nucleus" "$scratch/nucleus"
ln -s "$root/services" "$scratch/services"
for name in forget_job reuse_job root_directory; do
    pkg="$scratch/tests/$name"
    cp -R tests/vesh "$pkg"
    cat "tests/negative/$name.ves" >> "$pkg/src/lib.ves"
    case "$name" in
        forget_job) code=E0302 ;;
        reuse_job) code=E0303 ;;
        root_directory) code=E1599 ;;
    esac
    reject "$pkg" "$code"
done
echo "checked job custody, adoption, timeout, drain, fence and escrow cancellation"

#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package services/vesh
check_package services/vesh/stream
replay_package tests/vesh-stream
replay_package tests/vesh
# The evaluator cannot scope the temporary and persistent region types.
check_package services/vesh/scope
check_package tests/epoch
test "$("$vesper" jit tests/epoch)" = 42
native_package tests/epoch
mkdir -p "$scratch/tests"
ln -s "$root/nucleus" "$scratch/nucleus"
ln -s "$root/services" "$scratch/services"
for name in forget_job reuse_job root_directory reverse_semisolate; do
    pkg="$scratch/tests/$name"
    if test "$name" = reverse_semisolate; then
        cp -R tests/epoch "$pkg"
    else
        cp -R tests/vesh "$pkg"
    fi
    cat "tests/negative/$name.ves" >> "$pkg/src/lib.ves"
    case "$name" in
        forget_job) code=E0302 ;;
        reuse_job) code=E0303 ;;
        root_directory) code=E1599 ;;
        reverse_semisolate) code=E0315 ;;
    esac
    reject "$pkg" "$code"
done
echo "checked job custody, adoption, timeout, drain, fence and escrow cancellation"

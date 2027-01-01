#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
sh scripts/vesper-source.sh
check_impl_package pod/domain
check_package tests/domain
native_package tests/domain

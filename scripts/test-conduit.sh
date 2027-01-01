#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package services/conduit
replay_package tests/conduit
check_package services/conduit/plot
replay_package tests/conduit-plot
python3 scripts/test_conduit_plot.py
python3 scripts/test_conduit_ipc.py
python3 scripts/test_conduit_stage.py
bin/conduit --boot > "$scratch/conduit.txt"
cmp brand/boot.txt "$scratch/conduit.txt"
printf 'abc\033]52;c;text\007def\033[2J\n' | bin/conduit --legacy > "$scratch/plain.txt"
printf 'abcdef\n' > "$scratch/want.txt"
cmp "$scratch/plain.txt" "$scratch/want.txt"
if printf '\033[2J' | bin/conduit --text > "$scratch/bad.txt" 2>/dev/null; then exit 1; fi
test ! -s "$scratch/bad.txt"

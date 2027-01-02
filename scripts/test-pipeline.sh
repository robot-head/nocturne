#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package services/pipeline
replay_package tests/pipeline
python3 scripts/test_plan.py
python3 scripts/test_stream.py
python3 scripts/test_runtime.py
python3 scripts/test_linux_stage.py
python3 scripts/test_terminal.py
python3 scripts/test_vesh_build.py
python3 scripts/test_history.py
check_package services/vesh/history
replay_package tests/history-wire
python3 scripts/test_history_sync.py
check_package services/preview/lane
check_package services/preview
replay_package tests/preview
cp -R services/preview "$scratch/tight"
sed -i 's/Fuel @<= 2048/Fuel @<= 4/g' "$scratch/tight/src/lib.ves"
reject "$scratch/tight" E1594
python3 scripts/test_complete.py
python3 scripts/test_cap.py

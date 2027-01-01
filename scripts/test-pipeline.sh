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
python3 scripts/test_terminal.py
python3 scripts/test_history.py

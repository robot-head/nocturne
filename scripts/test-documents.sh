#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package workspace/fugue
replay_package tests/fugue
python3 scripts/test_fugue.py
python3 scripts/test_workspace_doc.py
python3 scripts/workspace_proof.py

#!/bin/sh
# The trusted compiler invokes Lean on repository sources only.
set -eu
cd "$(dirname "$0")/.."
export VESPER=${VESPER:-vesper}
"$VESPER" check contracts/policy.ves --json
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
"$VESPER" lint contracts/policy.ves --json > "$scratch/lint.json"
python3 scripts/check_lint.py contracts/policy.ves "$scratch/lint.json"
python3 scripts/proof_gate.py
python3 scripts/test_policy_model.py

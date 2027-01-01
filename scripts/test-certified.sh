#!/bin/sh
# Exercise successful and rejected graft and Wasm switches with external replay.
set -eu
cd "$(dirname "$0")/.."
sh scripts/vesper-source.sh
: "${VESPER_LOGOS42_ROOT:?Set VESPER_LOGOS42_ROOT to the prepared Logos tool directory}"
if test -z "${VESPER_LOGOS42:-}"; then
    VESPER_LOGOS42=$(python3 scripts/build-logos.py)
    export VESPER_LOGOS42
fi
python3 scripts/test_proof_closure.py
python3 scripts/test_reduction_proof.py
python3 scripts/test_source_receipts.py
python3 scripts/test_wasm_proof.py
python3 scripts/test_wasm_native.py
python3 scripts/test_astral_wasm.py
python3 scripts/test_astral_pcc.py
python3 scripts/test_atelier_replay.py

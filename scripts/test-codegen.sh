#!/bin/sh
# Release check of the pinned compiler's instruction selection and failure edges.
set -eu
cd "$(dirname "$0")/.."
sh scripts/vesper-source.sh
: "${VESPER_LOGOS42_ROOT:?Set VESPER_LOGOS42_ROOT to the prepared Logos tool directory}"
if test -z "${VESPER_LOGOS42:-}"; then
    VESPER_LOGOS42=$(python3 scripts/build-logos.py)
    export VESPER_LOGOS42
fi
python3 scripts/codegen_proof.py

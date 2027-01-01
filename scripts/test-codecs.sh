#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
sh scripts/vesper-source.sh
: "${VESPER_LOGOS42_ROOT:?Set VESPER_LOGOS42_ROOT to the prepared Logos tool directory}"
if test -z "${VESPER_LOGOS42:-}"; then
    VESPER_LOGOS42=$(python3 scripts/build-logos.py)
    export VESPER_LOGOS42
fi
if test -z "${NOCTURNE_VELLO:-}"; then
    NOCTURNE_VELLO=$(sh scripts/build-vello.sh)
    export NOCTURNE_VELLO
fi
python3 scripts/build-codecs.py "$@"
python3 scripts/test_wasm_reactor.py
python3 scripts/test_lumen_codecs.py

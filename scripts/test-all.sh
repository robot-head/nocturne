#!/bin/sh
# Use a single compiler for every package and every boot image.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
export VESPER=${VESPER:-vesper}
"$VESPER" --version
python3 scripts/test_library_cache.py
sh scripts/test-nucleus.sh
sh scripts/test-engines.sh
sh scripts/test-grafts.sh
sh scripts/test-tuner.sh
sh scripts/test-kv.sh
sh scripts/test-services.sh
sh scripts/test-pulse.sh
sh scripts/test-drivers.sh
sh scripts/test-xdp.sh
sh scripts/test-copier.sh
sh scripts/test-oxbow.sh
sh scripts/test-conduit.sh
sh scripts/test-control.sh
sh scripts/test-wallet.sh
sh scripts/test-vesh.sh
sh scripts/test-syntax.sh
sh scripts/test-prism.sh
sh scripts/test-workspace.sh
sh scripts/test-observer.sh
sh scripts/test-vault.sh
sh scripts/test-archive.sh
sh scripts/test-pipeline.sh
sh scripts/test-rv64.sh
sh scripts/test-ports.sh
sh scripts/test-astral.sh
sh scripts/test-proofs.sh
sh scripts/test-glass.sh
sh scripts/test-documents.sh
sh scripts/test-certified.sh
sh scripts/test-folio.sh

#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
out=${NOCTURNE_AEGIS_TARGET:-build/oci}
export CC_wasm32_unknown_unknown=${CC_wasm32_unknown_unknown:-clang}
export AR_wasm32_unknown_unknown=${AR_wasm32_unknown_unknown:-llvm-ar}
# Some embedded Clang distributions include the Wasm backend but omit
# the builtin C headers. Use the pinned Zig package in that case.
if [ -z "${CFLAGS_wasm32_unknown_unknown:-}" ] &&
    [ ! -f "$("$CC_wasm32_unknown_unknown" --print-resource-dir)/include/stddef.h" ]; then
    include=$(python3 -c 'from pathlib import Path; import ziglang; print(Path(ziglang.__file__).resolve().parent/"lib/include")')
    export CFLAGS_wasm32_unknown_unknown="-isystem $include"
fi
export RUSTFLAGS="-C link-arg=--max-memory=67108864"
cargo build --release --locked --target wasm32-unknown-unknown --target-dir "$out" \
    --manifest-path aegis/unpack/Cargo.toml
python3 - "$out/wasm32-unknown-unknown/release/aegis_unpack.wasm" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, "scripts")
from servo_artifact import install
install(Path(sys.argv[1]), name="aegis-unpack.wasm")
PY

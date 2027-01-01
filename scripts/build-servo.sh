#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# No sources of host entropy or OS imports. The Wasm engine also checks the
# import vector independently. Use a single release build directory per host.
export RUSTFLAGS='--cfg getrandom_backend="unsupported" -C link-arg=--max-memory=67108864'
out=${NOCTURNE_SERVO_TARGET:-build/servo}
cargo build --release --locked --target wasm32-unknown-unknown --target-dir "$out" \
  --manifest-path lumen/servo/Cargo.toml
python3 scripts/servo_artifact.py "$out/wasm32-unknown-unknown/release/lumen_servo.wasm"

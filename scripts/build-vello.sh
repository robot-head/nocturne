#!/bin/sh
# Only the offscreen driver links Rust and wgpu. The display policy and
# geometry checks live in Vesper and have no dependence on this build.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
cargo build --locked --manifest-path vesperglass/vello/Cargo.toml --target-dir build/vello >&2
printf '%s\n' "$root/build/vello/debug/nocturne-vello"

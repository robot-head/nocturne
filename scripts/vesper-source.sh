#!/bin/sh
# Vesper packages such as Pulse are source dependencies, separate from
# the CLI executable. Reuse a checkout at the compiler's revision.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
source_tree=${VESPER_SOURCE:-}
if test -z "$source_tree"; then
    source_tree=$(sh scripts/build-vesper.sh --source --locked)
fi
source_tree=$(CDPATH= cd -- "$source_tree" && pwd -P)
test "$(git -C "$source_tree" rev-parse HEAD)" = "$(cat tools/vesper.rev)" || {
    echo "Expected the Vesper revision in tools/vesper.rev" >&2
    exit 1
}
test -f "$source_tree/packages/vesper-std/core/Loom.toml"
mkdir -p build
if test -L build/vesper; then
    if test "$(readlink build/vesper)" = "$source_tree"; then exit 0; fi
    ln -sfnT "$source_tree" build/vesper
else
    ln -sT "$source_tree" build/vesper
fi

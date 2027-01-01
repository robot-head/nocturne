#!/bin/sh
# Build upstream's self-hosted CLI and its sibling tools. Progress goes to
# stderr so the command can provide a single path to the caller.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
remote=https://github.com/robot-head/vesper.git
source_only=false
if test "${1:-}" = --source; then
    source_only=true
    shift
fi
test "$#" -le 1
case ${1:-main} in
    main)
        rev=$(git ls-remote --exit-code "$remote" refs/heads/main | cut -f1)
        ;;
    --locked) rev=$(cat "$root/tools/vesper.rev") ;;
    *) echo "usage: $0 [--source] [main|--locked]" >&2; exit 2 ;;
esac
case "$rev" in
    *[!0-9a-f]*|'') echo "invalid Vesper revision" >&2; exit 1 ;;
esac
test "${#rev}" -eq 40
cache=${NOCTURNE_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/nocturne}
mkdir -p "$cache"
cd "$cache"
src="vesper-$rev"
if ! test -d "$src"; then
    checkout=$(mktemp -d ./checkout.XXXXXXXX)
    trap 'rm -rf "$checkout"' EXIT HUP INT TERM
    git init -q "$checkout"
    git -C "$checkout" lfs install --local >&2
    git -C "$checkout" remote add origin "$remote"
    git -C "$checkout" fetch --depth=1 origin "$rev" >&2
    GIT_LFS_SKIP_SMUDGE=1 git -C "$checkout" checkout -q --detach FETCH_HEAD
    git -C "$checkout" lfs pull --include=bootstrap/stage2-seed/stage2.wasm >&2
    mv -T "$checkout" "$src"
    trap - EXIT HUP INT TERM
fi
cd "$src"
test "$(git rev-parse HEAD)" = "$rev"
if test -n "$(git status --porcelain --untracked-files=no)"; then
    echo "Vesper checkout contains edits: $PWD" >&2
    exit 1
fi
test -s bootstrap/stage2-seed/stage2.wasm
if "$source_only"; then
    printf '%s\n' "$PWD"
    exit 0
fi
echo "Building Vesper at $rev" >&2
bazel build //:vesper_shipped >&2
test -x bazel-bin/shipped/vesper
printf '%s\n' "$PWD/bazel-bin/shipped/vesper"

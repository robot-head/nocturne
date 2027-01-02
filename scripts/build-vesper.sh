#!/bin/sh
# Resolve the published compiler or explicitly request a source checkout
# or Bazel build. Keep stdout to one path for use in command substitution.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
remote=https://github.com/robot-head/vesper.git
case "${1:-main}" in
    --source) source_only=true; shift ;;
    --from-source) source_only=false; shift ;;
    main) test "$#" -le 1; exec python3 "$root/scripts/vesper_release.py" ;;
    --locked) test "$#" -eq 1; exec python3 "$root/scripts/vesper_release.py" --locked ;;
    *) echo "usage: $0 [--source|--from-source] [main|--locked]" >&2; exit 2 ;;
esac
test "$#" -le 1
case ${1:-main} in
    main)
        rev=$(git ls-remote --exit-code "$remote" refs/heads/main | cut -f1)
        ;;
    --locked) rev=$(cat "$root/tools/vesper.rev") ;;
    *) echo "usage: $0 [--source|--from-source] [main|--locked]" >&2; exit 2 ;;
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
    git -C "$checkout" remote add origin "$remote"
    git -C "$checkout" fetch --depth=1 origin "$rev" >&2
    GIT_LFS_SKIP_SMUDGE=1 git -C "$checkout" checkout -q --detach FETCH_HEAD
    mv -T "$checkout" "$src"
    trap - EXIT HUP INT TERM
fi
cd "$src"
test "$(git rev-parse HEAD)" = "$rev"
if test -n "$(git status --porcelain --untracked-files=no)"; then
    echo "Vesper checkout contains edits: $PWD" >&2
    exit 1
fi
if "$source_only"; then
    test -s packages/vesper-std/core/Loom.toml
    printf '%s\n' "$PWD"
    exit 0
fi
git lfs install --local >&2
git lfs pull --include=bootstrap/stage2-seed/stage2.wasm >&2
test -s bootstrap/stage2-seed/stage2.wasm
echo "Building Vesper at $rev" >&2
bazel build //:vesper_shipped >&2
test -x bazel-bin/shipped/vesper
printf '%s\n' "$PWD/bazel-bin/shipped/vesper"

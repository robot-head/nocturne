#!/bin/sh
# Replay Nocturne's allocation-free custody transitions under the real Vesper CLI.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM

lint_checked() {
    target=$1
    if ! "$vesper" lint "$target" --json > "$scratch/lint.json"; then
        cat "$scratch/lint.json"
        return 1
    fi
    cat "$scratch/lint.json"
    python3 scripts/check_lint.py "$target" "$scratch/lint.json"
}

"$vesper" check nucleus --json
lint_checked nucleus
"$vesper" check tests/extent --json
lint_checked tests/extent
test "$("$vesper" run tests/extent)" = 42

# White-box controls are concatenated with the exact implementation so they
# can exercise internal authority transitions without exporting test destructors.
cat nucleus/src/lib.ves tests/replay.ves > "$scratch/replay.ves"
"$vesper" check "$scratch/replay.ves" --json
lint_checked "$scratch/replay.ves"
test "$("$vesper" run "$scratch/replay.ves")" = 42
test "$("$vesper" jit "$scratch/replay.ves")" = 42
"$vesper" build "$scratch/replay.ves" --simple -o "$scratch/replay-native"
if "$scratch/replay-native"; then
    status=0
else
    status=$?
fi
test "$status" = 42

reject() {
    target=$1
    expected=$2
    if "$vesper" check "$target" --json > "$scratch/diagnostics" 2> "$scratch/error"; then
        echo "unexpected acceptance: $target" >&2
        return 1
    fi
    actual=$(grep -o '"code":"[^"]*"' "$scratch/diagnostics" | sort -u)
    test "$actual" = "\"code\":\"$expected\""
    echo "rejected: $target ($expected)"
}

for name in forget_frame duplicate_frame forget_shootdown; do
    cat nucleus/src/lib.ves "tests/negative/$name.ves" > "$scratch/$name.ves"
    case "$name" in
        duplicate_frame) code=E0303 ;;
        *) code=E0302 ;;
    esac
    reject "$scratch/$name.ves" "$code"
done
reject tests/private-rejection E0112
echo "Nocturne nucleus transition and rejection controls passed."

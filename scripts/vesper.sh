# Common assertions for the Vesper package replays. Call after setting
# vesper and a private scratch directory in the caller.
check_package() {
    "$vesper" check "$1" --json
    if ! "$vesper" lint "$1" --json > "$scratch/lint.json"; then
        cat "$scratch/lint.json" >&2
        return 1
    fi
    python3 scripts/check_lint.py "$1" "$scratch/lint.json" || {
        cat "$scratch/lint.json" >&2
        return 1
    }
    echo "checked and linted $1"
}

replay_package() {
    check_package "$1"
    execute_package "$1"
}

execute_package() {
    for engine in run jit; do
        actual=$("$vesper" "$engine" "$1")
        if test "$actual" != 42; then
            echo "$engine failed for $1, expected 42, got $actual" >&2
            return 1
        fi
    done
    native_package "$1"
    echo "replayed $1 in evaluator, JIT and native executable"
}

native_package() {
    "$vesper" build "$1" --simple -o "$scratch/replay-native"
    status=0
    "$scratch/replay-native" || status=$?
    if test "$status" != 42; then
        echo "native replay failed for $1, expected 42, got $status" >&2
        return 1
    fi
}

reject() {
    if "$vesper" check "$1" --json > "$scratch/diagnostics" 2> "$scratch/error"; then
        echo "unexpected acceptance of $1" >&2
        return 1
    fi
    if ! python3 -c '
import json, sys
errors = json.load(sys.stdin)
if not errors or any(d["code"] != sys.argv[1] for d in errors):
    sys.exit(1)
' "$2" < "$scratch/diagnostics"; then
        cat "$scratch/diagnostics" "$scratch/error" >&2
        return 1
    fi
    echo "rejected $1 ($2)"
}

check_impl_package() {
    "$vesper" check "$1" --json
    impl_copy=$(mktemp -d "$scratch/impl.XXXXXX")/mirror
    "$vesper" lint "$1" --json > "$scratch/impl.json"
    python3 scripts/check_impls.py "$1" "$scratch/impl.json" "$impl_copy"
    "$vesper" lint "$impl_copy" --json > "$scratch/mirror.json" || {
        head -c 1200 "$scratch/mirror.json" >&2
        return 1
    }
    python3 scripts/check_impls.py "$1" "$scratch/mirror.json" "$impl_copy" --confirm
}

# Vesper package lint currently tries to open the synthetic $holes.ves
# module when a dependency uses destination-passing syntax. Typecheck the
# entire package and require a complete, clean report for every source.
check_hole_package() {
    "$vesper" check "$1" --json
    find "$1/src" -type f -name '*.ves' -print > "$scratch/hole-files"
    test -s "$scratch/hole-files"
    while IFS= read -r file; do
        "$vesper" lint "$file" --json > "$scratch/hole-lint.json"
        python3 scripts/check_lint.py "$file" "$scratch/hole-lint.json"
    done < "$scratch/hole-files"
    echo "checked and linted all source files in $1"
}

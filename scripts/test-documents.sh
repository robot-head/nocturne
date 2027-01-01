#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package workspace/fugue
replay_package tests/fugue
python3 scripts/test_fugue.py
python3 scripts/test_workspace_doc.py
python3 scripts/workspace_proof.py
contract=contracts/workspace.ves
"$vesper" check "$contract" --json
test "$("$vesper" run "$contract")" = 42
for mutation in 's/self.repr.packed$/self.repr.frontier/' 's/self.repr.marks$/self.repr.depth/'; do
    sed "$mutation" "$contract" > "$scratch/observer.ves"
    if "$vesper" check "$scratch/observer.ves" > "$scratch/error" 2>&1; then
        echo "accepted an observer of hidden document structure" >&2
        exit 1
    fi
    grep -q E1598 "$scratch/error"
done
check_package workspace/content
replay_package tests/content-equality
python3 scripts/test_document_content.py

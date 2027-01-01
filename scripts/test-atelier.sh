#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
sh scripts/vesper-source.sh
contract=contracts/atelier.ves
"$vesper" check "$contract" --json
test "$("$vesper" run "$contract")" = 42
sed 's/self.repr.public_sig_blake3$/self.repr.private_body_edit_seq/' "$contract" > "$scratch/leak.ves"
if "$vesper" check "$scratch/leak.ves" > "$scratch/error" 2>&1; then
    echo "accepted an observer of private body edits" >&2
    exit 1
fi
grep -q E1598 "$scratch/error"
check_package atelier/marks
check_hole_package atelier/mark-tree
check_hole_package tests/editor-marks
execute_package tests/editor-marks
check_package atelier/ranker
check_package tests/ranker
python3 scripts/native_replay.py tests/ranker
python3 scripts/test_atelier_rank.py
check_package atelier/frontend
check_package tests/editor-frontend
native_package tests/editor-frontend
python3 scripts/test_atelier_front.py
python3 scripts/test_atelier_revisions.py
python3 scripts/test_atelier_scope.py
check_package atelier/goals
check_package tests/goals
native_package tests/goals
python3 scripts/test_atelier_sundance.py
python3 scripts/test_atelier_obligations.py
check_package atelier/chronicle
check_package tests/chronicle
native_package tests/chronicle
python3 scripts/test_chronicle.py
python3 scripts/test_atelier_machine.py
check_package atelier/checker
python3 -m unittest discover -s scripts -p 'test_atelier_c*.py'
python3 scripts/test_atelier_lense.py
python3 scripts/test_glass_atelier.py
python3 scripts/test_atelier_extension.py
check_package atelier/unit
python3 scripts/test_atelier_unit.py
python3 scripts/test_atelier_review.py
python3 scripts/test_glass_review.py

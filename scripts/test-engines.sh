#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh

cp -R nucleus "$scratch/nucleus"
"$vesper" check engines --json
"$vesper" lint engines --json > "$scratch/models.json"
python3 scripts/check_models.py "$scratch/models.json" "$scratch/methods"
check_package "$scratch/methods"
echo "checked all 69 specialized method bodies"
replay_package tests/engines

cp -R engines "$scratch/engines"
cat tests/model_shootdown.ves >> "$scratch/engines/src/lib.ves"
"$vesper" check "$scratch/engines" --json
execute_package "$scratch/engines"
mkdir "$scratch/tests"
cp -R tests/engines "$scratch/tests/mixed"
cat tests/negative/mixed_cursor.ves >> "$scratch/tests/mixed/src/lib.ves"
reject "$scratch/tests/mixed" E0200
grep -q 'HashCursor.*RadixCursor' "$scratch/diagnostics"
cp -R tests/engines "$scratch/tests/trap"
cat tests/negative/mixed_trap.ves >> "$scratch/tests/trap/src/hardware.ves"
reject "$scratch/tests/trap" E0200
grep -q 'ArmTrap.*RvTrap' "$scratch/diagnostics"
cp -R tests/engines "$scratch/tests/granule"
cat tests/negative/mixed_m4.ves >> "$scratch/tests/granule/src/hardware.ves"
reject "$scratch/tests/granule" E0200
grep -q 'AppleM4Ctx.*ArmTrap' "$scratch/diagnostics"

# The word-valued quotient front end has separate source diagnostics.
# This exercises congruence in the source checker and evaluator. The
# native receipt checker currently accepts a smaller Boolean fragment.
"$vesper" check contracts/vspace.ves --json
test "$("$vesper" run contracts/vspace.ves)" = 42
sed 's/self.repr.pages <</self.repr.rehashes <</' contracts/vspace.ves > "$scratch/leak.ves"
if "$vesper" check "$scratch/leak.ves" > "$scratch/error" 2>&1; then
    echo "accepted a non-congruent observer" >&2
    exit 1
fi
grep -q E1598 "$scratch/error"
echo "checked VSpace observers and rejected disclosure of hidden rehash history"

#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package astral
replay_package tests/admission
python3 scripts/test_arm_admission.py
check_package astral/machine
replay_package tests/machine
"$vesper" check contracts/realisation.ves --json
test "$("$vesper" run contracts/realisation.ves)" = 42
sed 's/self.repr.a$/self.repr.stamp/' contracts/realisation.ves > "$scratch/provenance.ves"
if "$vesper" check "$scratch/provenance.ves" > "$scratch/provenance.log" 2>&1; then
    echo "accepted a non-congruent provenance observer" >&2
    exit 1
fi
grep -q E1598 "$scratch/provenance.log"
check_hole_package astral/profile
check_hole_package astral/realisation
check_hole_package tests/realisation
execute_package tests/realisation
python3 scripts/test_astral_profile.py
check_package astral/calculus
replay_package tests/calculus
python3 scripts/test_calculus.py
sh scripts/vesper-source.sh
check_package astral/envelope
replay_package tests/envelope
python3 scripts/test_vpkg.py
python3 scripts/test_astral_manifest.py
python3 scripts/test_shards.py
python3 scripts/test_astral_store.py
python3 scripts/test_astral_cli.py
check_package drivers/firmware
replay_package tests/coprocessor
python3 scripts/test_astral_firmware.py
check_package astral/fault
replay_package tests/fault
python3 scripts/test_astral_fault.py
check_package astral/collective
check_package astral/copier
check_package astral/pager
replay_package tests/pager
python3 scripts/test_astral_pager.py
check_package astral/receipt
check_package tests/receipt
native_package tests/receipt
python3 scripts/test_astral_receipt.py
check_package astral/seal
replay_package tests/seal
python3 scripts/test_policy_image.py
python3 scripts/test_astral_policy.py
python3 scripts/test_graft_service.py
python3 scripts/test_crucible.py

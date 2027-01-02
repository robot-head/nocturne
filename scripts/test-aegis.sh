#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package aegis
check_package aegis/gpu
replay_package tests/aegis-gpu
reject tests/abandon-gpu-grant E0302
check_package aegis/elf
check_package aegis/sentry
check_package aegis/wayland
replay_package tests/wayland
check_package nucleus/hv
check_package nucleus/hv/virt
replay_package tests/stage2
replay_package tests/sentry
replay_package tests/aegis
check_package atelier/linux
replay_package tests/crucible-linux
sh scripts/vesper-source.sh
: "${VESPER_LOGOS42_ROOT:?Set VESPER_LOGOS42_ROOT to the prepared Logos tool directory}"
if test -z "${VESPER_LOGOS42:-}"; then
    VESPER_LOGOS42=$(python3 scripts/build-logos.py)
    export VESPER_LOGOS42
fi
sh scripts/build-aegis.sh
python3 scripts/test_aegis_oci.py
python3 scripts/test_gpu_grant.py
python3 scripts/test_aegis_vm.py
python3 scripts/test_wayland_bridge.py
python3 scripts/test_wayland_linux.py
python3 scripts/test_stage2.py
python3 scripts/test_aegis_elf.py
python3 scripts/test_sentry.py
python3 scripts/test_aegis_musl.py
python3 scripts/test_aegis_busybox.py
python3 scripts/test_aegis_dynamic.py
python3 scripts/test_crucible_linux.py

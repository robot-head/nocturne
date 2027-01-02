#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package nucleus/display
replay_package tests/display
check_package drivers/transport
check_package drivers/rtkit
replay_package tests/rtkit
sh scripts/vesper-source.sh
check_package drivers/dart
replay_package tests/dart
python3 scripts/test_dart.py
python3 scripts/test_rtkit.py
check_package drivers/ans
replay_package tests/ans
python3 scripts/test_ans.py
check_package drivers/apple_agx_dcp
replay_package tests/apple_agx_dcp
check_package drivers/uat
replay_package tests/uat
python3 scripts/test_uat.py
python3 scripts/test_apple_agx_dcp.py
check_package drivers/nv_ad102/gpfifo
check_package drivers/nv_ad102
replay_package tests/nv_ad102
python3 scripts/test_nv_ad102.py
sh scripts/test-gpu.sh
replay_package tests/block-bus
check_package tests/nvme-bus
native_package tests/nvme-bus
check_package drivers
replay_package tests/drivers
check_package drivers/broker
replay_package tests/broker-wire
python3 scripts/test_broker_wire.py
check_package drivers/nic
replay_package tests/nic
python3 scripts/test_nic.py
check_package drivers/keyboard
replay_package tests/keyboard
python3 scripts/test_keyboard.py
check_package astral/loader
check_package drivers/phy
python3 scripts/phy.py test

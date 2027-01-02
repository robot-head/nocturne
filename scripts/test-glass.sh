#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package vesperglass
replay_package tests/glass
check_package vesperglass/shell
replay_package tests/shell
check_package cartograph
replay_package tests/cartograph
check_package observatory
check_package tests/observatory
test "$("$vesper" run tests/observatory)" = 42
native_package tests/observatory
check_package keystone
replay_package tests/keystone
check_package loupe
replay_package tests/loupe
reject tests/duplicate-view E0303
reject tests/private-view E0112
check_package vesperglass/seat
replay_package tests/seat
check_package vesperglass/feedforward
replay_package tests/feedforward
check_hole_package vesperglass/cells
check_hole_package tests/cells
execute_package tests/cells
check_package vesperglass/cadence
check_package tests/cadence
test "$("$vesper" run tests/cadence)" = 42
native_package tests/cadence
check_package vesperglass/swap
replay_package tests/swap
check_package vesperglass/kms
python3 scripts/test_display.py
check_package vesperglass/tiles
check_package tests/tiles
native_package tests/tiles
python3 scripts/test_glass_tiles.py
sh scripts/build-vello.sh
cargo test --locked --manifest-path vesperglass/vello/Cargo.toml --target-dir build/vello
python3 scripts/test_tile_compute.py
python3 scripts/test_aegis_gpu.py
python3 scripts/test_glass_render.py
check_package vesperglass/layout
replay_package tests/layout
python3 scripts/test_glass_layout.py
check_package vesperglass/input
python3 scripts/test_glass_input.py
check_package vesperglass/spine
replay_package tests/spine
python3 scripts/test_glass_spine.py
check_hole_package vesperglass/views
check_hole_package tests/views
execute_package tests/views
check_hole_package vesperglass/tree
check_hole_package tests/tree
execute_package tests/tree
python3 scripts/test_glass_views.py
check_package vesperglass/scan
check_package tests/tile-scan
native_package tests/tile-scan
check_package vesperglass/tiler
python3 scripts/test_glass_art.py
check_package vesperglass/frame
check_package tests/frame-clock
test "$("$vesper" run tests/frame-clock)" = 42
native_package tests/frame-clock
python3 scripts/test_glass_clock.py
check_package vesperglass/planes
python3 scripts/test_glass_planes.py
python3 scripts/test_glass_manager.py
python3 scripts/test_glass_shell.py
python3 scripts/test_glass_lens.py
python3 scripts/test_cartograph.py
python3 scripts/test_glass_observatory.py
python3 scripts/test_glass_keystone.py
python3 scripts/test_glass_loupe.py
python3 scripts/test_glass_powerbox.py
python3 scripts/test_glass_share.py
python3 scripts/test_glass_terminal.py
python3 scripts/test_linux_diag.py
python3 scripts/test_glass_grid.py
python3 scripts/test_glass_jobs.py
check_hole_package examples/evening
execute_package examples/evening
python3 scripts/test_glass_clients.py
python3 scripts/test_glass_desktop.py
python3 scripts/test_glass_linux.py
python3 scripts/test_glass_dcp.py
python3 scripts/test_glass_host.py
python3 scripts/test_glass_lumen.py
check_package vesperglass/constellation
replay_package tests/constellation
check_package vesperglass/constellation
replay_package tests/constellation
python3 scripts/test_glass_constellation.py

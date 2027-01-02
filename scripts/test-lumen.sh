#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
sh scripts/vesper-source.sh
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
check_package lumen/origin
replay_package tests/origin
reject tests/reused-origin E0303
check_package lumen/capsule
replay_package tests/capsule
reject tests/foreign-origin E1596
check_package lumen/gate
python3 scripts/test_lumen_origin.py
python3 scripts/test_lumen_network.py
python3 scripts/test_guest_network.py
check_package lumen/dom
replay_package tests/dom
reject tests/dom-escape E0792
reject tests/dom-socket E0700
reject tests/dom-files E0700
check_package lumen/agent
replay_package tests/agent
reject tests/drop-taint E0401
check_package lumen/renderer
python3 scripts/test_confinement.py
python3 scripts/test_lumen_dom.py
check_package lumen/html
replay_package tests/html
python3 scripts/test_lumen_html.py
check_package lumen/view
check_package lumen/reader
replay_package tests/reader
python3 scripts/test_lumen_reader.py
check_package lumen/style
check_package tests/style
native_package tests/style
check_package lumen/cascade
check_package tests/cascade
native_package tests/cascade
python3 scripts/test_lumen_style.py
python3 scripts/test_lumen_css.py
check_hole_package lumen/boxes
check_hole_package tests/layout-box
execute_package tests/layout-box
check_hole_package lumen/reflow
check_hole_package tests/reflow
execute_package tests/reflow
python3 scripts/test_lumen_reflow.py
python3 scripts/test_lumen_flow.py
python3 scripts/test_lumen_frames.py
python3 scripts/test_lumen_agent.py
check_impl_package lumen/crypto
replay_package tests/webcrypto
python3 scripts/test_lumen_crypto.py
check_package lumen/sandbox
replay_package tests/sandbox
python3 scripts/test_wasm_plan.py
check_package lumen/integer
replay_package tests/integer
check_package lumen/image
replay_package tests/guest-image
check_package lumen/media
replay_package tests/media
python3 scripts/test_lumen_media.py
check_package lumen/servo
replay_package tests/servo
reject tests/servo-pipe E0700
check_package lumen/envelope
python3 scripts/test_display_pipe.py

#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
vesper=${VESPER:-vesper}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
. scripts/vesper.sh
sh scripts/vesper-source.sh
check_impl_package pod/domain
check_package tests/domain
native_package tests/domain
check_package pod/transfer
check_package tests/pod-transfer
native_package tests/pod-transfer
python3 scripts/test_pod_transport.py
check_package pod/pipe
replay_package tests/pod-pipe
check_package services/reconcile
reject tests/negative/clock_ghost.ves E1598
reject tests/negative/clock_twice.ves E0303
replay_package tests/reconcile
check_package pod/clock
check_package pod/ledger
check_package tests/pod-ledger
native_package tests/pod-ledger
python3 scripts/test_pod_ledger.py
python3 scripts/test_pod_storage.py
python3 scripts/test_pod.py
python3 scripts/test_pod_pipe.py
python3 scripts/test_pod_tempest.py
check_package pod/cpu
check_package tests/pod-cpu
native_package tests/pod-cpu
python3 scripts/test_pod_cpu.py
sh scripts/test-pod-cli.sh
python3 scripts/test_pod_trace.py

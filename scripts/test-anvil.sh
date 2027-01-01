#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT HUP INT TERM
export ANVIL_JUNIT="$scratch/consumer.xml"
vesper=${VESPER:-vesper}
if test -n "${VESPER_ANVIL:-}"; then
    "$VESPER_ANVIL" --require-all-capabilities --engines unit nucleus "$(command -v "$vesper")"
else
    "$vesper" anvil --require-all-capabilities --engines unit nucleus
fi
python3 - "$ANVIL_JUNIT" <<'PY'
from pathlib import Path
import sys
from xml.etree import ElementTree

report = ElementTree.parse(sys.argv[1]).getroot()
expected = sorted("tests/"+f.name for f in Path("nucleus/tests").iterdir()
                  if f.suffix == ".ves" or (f/"Loom.toml").is_file())
if (not expected or report.tag != "testsuite" or int(report.get("tests")) != len(expected)
        or any(report.get(k) != "0" for k in ("skipped", "failures", "errors"))
        or sorted(c.get("name") for c in report.iter("testcase")) != expected):
    raise SystemExit("incomplete Anvil run")
PY

"""Run Vesper properties on canonical sources."""
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from proof_gate import read_report
from rv64 import ROOT, VESPER, require

BASE = ROOT/"tests/properties"
CASES = {"tree": "donation", "fields": "write_completion", "wire": "wire_roundtrip"}


def source(name):
    # Vesper's loose-file test and coverage runners both consume a single
    # compilation unit. Use the complete CDT implementation and copy the
    # exact wire declaration so neither can drift from the shipping package.
    if name == "tree":
        prefix = (ROOT/"nucleus/src/cdt.ves").read_text()
    else:
        driver = (ROOT/"drivers/transport/src/lib.ves").read_text()
        wire, = re.findall(r"^pub wire struct NvmeCqeWire \{[^{}]*^\}$", driver, re.M)
        prefix = wire+"\n\n"+(BASE/"packet.ves.in").read_text()
    body = (BASE/(name+".ves.in")).read_text()
    return prefix+"\n"+body


def properties(path, name):
    args = [VESPER, "test", path.name, "--no-cache", "--fail-not-run", "--json"]
    result = subprocess.run(args, cwd=path.parent, capture_output=True, timeout=1800)
    require(not result.returncode, (result.stdout+result.stderr)[:1600])
    answer = read_report(result.stdout)
    count = 1 if name == "fields" else 2
    suite, = answer["files"]
    rows = {t["name"]: t for t in suite["tests"]}
    require(answer["mode"] == "unit" and answer["passed"] is True and answer["failed"] == 0
            and suite["passed"] is True and suite["file"] == path.name
            and answer["total"] == len(rows) == len(suite["tests"]) == count, "incomplete run")
    if count == 2:
        unit = rows["test_boundary"]
        require(unit["anvil_mode"] == "Unit" and unit["passed"] is True
                and unit["result"] == "true" and unit["engine"] == "evaluator"
                and unit["message"] == "ok", "boundary test did not run")
    case = rows[CASES[name]]
    require(case["anvil_mode"] == "Property" and case["passed"] is True and
            case["engine"] == "crucible" and case["cached"] is False and
            case["message"] == "ok (64 case(s))", "property did not run")
    print(CASES[name], case["message"], flush=True)


def main():
    with TemporaryDirectory() as tmp:
        for name in CASES:
            path = Path(tmp)/(name+".ves")
            path.write_text(source(name))
            properties(path, name)


if __name__ == "__main__":
    main()

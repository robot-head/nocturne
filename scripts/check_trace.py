"""Independently require constant redaction and relint the one generated method."""
import json
from pathlib import Path
import shutil
import sys

from check_lint import invalid_constant, require, unique_object, validate


def main(report, destination):
    root = Path("grafts/trace").resolve()
    target = root / "src/lib.ves"
    document = json.loads(report.read_text(), object_pairs_hook=unique_object,
                          parse_constant=invalid_constant)
    source = target.read_bytes()
    method = (b"fn telemetry_attr(in self) -> TelemetryAttr {\n"
              b"        TelemetryAttr::Redacted\n    }")
    impl = b"impl Telemetrable for CapSlotId {\n    " + method + b"\n}"
    require(source.count(impl) == 1, "capability attributes must be unconditionally redacted")
    start = source.index(method)
    for item in document["files"]:
        if Path(item["path"]).resolve() == target:
            outcome = item["report"]["outcome"]
            require(outcome["excluded_generated_spans"] == [
                {"start": start, "end": start + len(method)}
            ] and outcome["excluded_generated_bodies"] == 1, "unaccounted method")
            outcome.update(excluded_generated_spans=[], excluded_generated_bodies=0)
    validate(root, document)
    shutil.copytree(root / "src", destination / "src")
    shutil.copy(root / "Loom.toml", destination)
    plain = method.replace(b"telemetry_attr(in self)", b"redact(in _id: CapSlotId)")
    source = source.replace(impl, plain).replace(b"id.telemetry_attr()", b"redact(in id)")
    (destination / "src/lib.ves").write_bytes(source)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))

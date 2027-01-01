"""Recheck each Vesper model body as a free function.

Lint schema v1 excludes synthesized dispatch methods. Account for their
precise byte ranges, require every other ordinary gate and emit a second
package for the unmodified strict lint pass. Keep the receiver and each
argument's passing mode. No suppression or unexamined range is allowed.
"""
import json
from pathlib import Path
import re
import shutil
import sys

from check_lint import invalid_constant, require, unique_object, validate


def extract(source):
    pieces = source.split(b"pub model ")
    require(len(pieces) == 4, "expected three named models")
    plain = [pieces[0]]
    spans = []
    offset = len(pieces[0])
    reference = None
    for model, family, cursor, body in zip(
        (b"Sv48Radix", b"ElasticCuckoo", b"FlattenedMpt"),
        (b"RADIX", b"CUCKOO", b"FLAT"),
        (b"RadixCursor", b"HashCursor", b"FlatCursor"),
        pieces[1:],
    ):
        offset += len(b"pub model ")
        require(body.startswith(model + b": MmuEngine for VSpace {\n"), "wrong model header")
        erased = body.replace(model, b"Model").replace(family, b"FAMILY").replace(cursor, b"Cursor")
        if reference is None:
            reference = erased.strip()
        require(erased.strip() == reference, "model operations diverged")
        methods = list(re.finditer(rb"(?ms)^    (fn (\w+)\(.*?^    \})", body))
        require(len(methods) == 15, "incomplete model")
        for match in methods:
            spans.append(dict(start=offset + match.start(1), end=offset + match.end(1)))
            method = match[1].replace(b"fn ", b"pub fn " + family.lower() + b"_", 1)
            method = method.replace(b" self", b" receiver", 1)
            method = re.sub(rb" receiver(\.\{[^}]+\})?", rb" receiver\1: VSpace", method, count=1)
            plain.append(re.sub(rb"\bself\b", b"receiver", method) + b"\n")
        offset += len(body)
    return spans, b"\n".join(plain)


def main(report, destination):
    package = Path("engines").resolve()
    spans, source = extract((package / "src/lib.ves").read_bytes())
    lint = json.loads(report.read_text(), object_pairs_hook=unique_object,
                      parse_constant=invalid_constant)
    require(len(lint["files"]) == 1, "unexpected model files")
    outcome = lint["files"][0]["report"]["outcome"]
    require(outcome["excluded_generated_spans"] == spans, "unexpected model exclusions")
    require(outcome["excluded_generated_bodies"] == len(spans), "wrong model count")
    # Only these 45 methods are transferred to the independent second check.
    outcome.update(excluded_generated_bodies=0, excluded_generated_spans=[])
    validate(package, lint)
    (destination / "src").mkdir(parents=True)
    shutil.copy(package / "Loom.toml", destination)
    (destination / "src/lib.ves").write_bytes(source)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))

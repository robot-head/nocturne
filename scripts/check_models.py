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


MODELS = {
    "lib.ves": (b"MmuEngine", b"VSpace", 15, (
        (b"Sv48Radix", b"RADIX", b"RadixCursor"),
        (b"ElasticCuckoo", b"CUCKOO", b"HashCursor"),
        (b"FlattenedMpt", b"FLAT", b"FlatCursor"),
    )),
    "hal.ves": (b"ArchHal", b"Port", 6, (
        (b"Rv64Rva23Hal", b"RV64", b"RvTrap"),
        (b"AArch64Armv9Hal", b"ARM64", b"ArmTrap"),
        (b"X86_64FredHal", b"X64", b"FredTrap"),
        (b"AppleM4Hal", b"M4_PORT", b"AppleM4Ctx"),
    )),
}


def extract(source, trait, receiver, count, models):
    pieces = source.split(b"pub model ")
    require(len(pieces) == len(models)+1, "wrong named model count")
    plain = [pieces[0]]
    spans = []
    offset = len(pieces[0])
    reference = None
    for (model, family, cursor), body in zip(models, pieces[1:], strict=True):
        offset += len(b"pub model ")
        require(body.startswith(model + b": " + trait + b" for " + receiver + b" {\n"), "wrong model header")
        erased = body.replace(model, b"Model").replace(family, b"FAMILY").replace(cursor, b"Cursor")
        if reference is None:
            reference = erased.strip()
        require(erased.strip() == reference, "model operations diverged")
        methods = list(re.finditer(rb"(?ms)^    (fn (\w+)\(.*?^    \})", body))
        require(len(methods) == count, "incomplete model")
        for match in methods:
            spans.append(dict(start=offset + match.start(1), end=offset + match.end(1)))
            method = match[1].replace(b"fn ", b"pub fn " + family.lower() + b"_", 1)
            method = method.replace(b" self", b" receiver", 1)
            method = re.sub(rb" receiver(\.\{[^}]+\})?", rb" receiver\1: " + receiver, method, count=1)
            plain.append(re.sub(rb"\bself\b", b"receiver", method) + b"\n")
        offset += len(body)
    return spans, b"\n".join(plain)


def main(report, destination):
    package = Path("engines").resolve()
    lint = json.loads(report.read_text(), object_pairs_hook=unique_object,
                      parse_constant=invalid_constant)
    require(len(lint["files"]) == len(MODELS), "unexpected model files")
    (destination / "src").mkdir(parents=True)
    shutil.copy(package / "Loom.toml", destination)
    for entry in lint["files"]:
        path = Path(entry["path"]).resolve()
        require(path.parent == package / "src" and path.name in MODELS, "unknown model file")
        spans, source = extract(path.read_bytes(), *MODELS[path.name])
        outcome = entry["report"]["outcome"]
        require(outcome["excluded_generated_spans"] == spans, "unexpected model exclusions")
        require(outcome["excluded_generated_bodies"] == len(spans), "wrong model count")
        # Only these exact methods are transferred to the independent second check.
        outcome.update(excluded_generated_bodies=0, excluded_generated_spans=[])
        (destination / "src" / path.name).write_bytes(source)
    validate(package, lint)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))

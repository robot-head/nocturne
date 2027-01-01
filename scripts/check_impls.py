"""Independently lint each ordinary impl or model body left out of Vesper lint v1.

Run twice. First identify the exact receiver and byte range of every
excluded method and append a free-function copy to a scratch package.
Then require a clean report for the full package with those copies.
Only the original method spans may be excluded on either run.
"""
import json
from pathlib import Path
import re
import shutil
import sys

from check_lint import invalid_constant, require, unique_object, validate


def mirror(source):
    spans, functions = [], []
    for block in re.finditer(rb"(?ms)^(?:impl|pub model) [^\n{]*? for (\w+) \{\n(.*?)^\}", source):
        owner = block[1]
        for method in re.finditer(rb"(?ms)^    (fn (\w+)\(.*?^    \})", block[2]):
            spans.append({"start": block.start(2)+method.start(1), "end": block.start(2)+method.end(1)})
            fn = method[1].replace(b"fn ", b"fn lint_" + str(len(spans)).encode() + b"_", 1)
            fn, n = re.subn(rb"\bself(\.\{[^}]*\})?(?=[,)])", rb"receiver\1: " + owner, fn, count=1)
            require(n == 1, "unsupported method receiver")
            functions.append(re.sub(rb"\bself\b", b"receiver", fn))
    return spans, source + b"\n" + b"\n".join(functions) + b"\n"


def check(package, report, scratch, second=False):
    package, scratch = package.resolve(), scratch.resolve()
    target = scratch if second else package
    lint = json.loads(report.read_text(), object_pairs_hook=unique_object, parse_constant=invalid_constant)
    if not second:
        shutil.copytree(package, scratch)
        # Relative source dependencies must still resolve from the scratch directory.
        manifest = scratch / "Loom.toml"
        manifest.write_text(re.sub(r'path = "([^"]+)"',
                                   lambda m: f'path = "{(package / m[1]).resolve()}"',
                                   manifest.read_text()))
    total = 0
    for item in lint["files"]:
        path = Path(item["path"]).resolve().relative_to(target)
        spans, source = mirror((package / path).read_bytes())
        outcome = item["report"]["outcome"]
        require(outcome["excluded_generated_spans"] == spans, "unaccounted excluded method")
        require(outcome["excluded_generated_bodies"] == len(spans), "wrong method count")
        outcome.update(excluded_generated_spans=[], excluded_generated_bodies=0)
        if second:
            require((scratch / path).read_bytes() == source, "different method copy")
        else:
            (scratch / path).write_bytes(source)
        total += len(spans)
    require(total > 0, "no excluded methods to check")
    validate(target, lint)
    if second:
        print(f"independently linted {total} impl bodies in {package.name}")


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:4]), second=len(sys.argv) == 5)

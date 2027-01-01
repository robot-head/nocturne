"""Compare visible text order for a pinned subset of WPT tree-construction data.

This projection cannot measure browser-wide conformance. It ignores non-text
nodes, markup, whitespace, parser diagnostics and attributes. Run offline with
a local cache of the six .dat files, or let the explicit test fetch them.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.request import urlopen

from lumen_dom import Invalid
from lumen_flow import Page
from lumen_html import document
from lumen_servo import Servo
from rv64 import ROOT

REVISION = "cd125d3e76cc2db5f67daee8acf529c8ac03ef6d"
ROOT_URL = f"https://raw.githubusercontent.com/web-platform-tests/wpt/{REVISION}/html/syntax/parsing/resources/"
SOURCES = {
    "tests1": "aada6e3d12d624051bc978694475bd6a12bcedd7758781ba62425314684d23f3",
    "tests2": "9cf76b5f4890065c04fc82ae828379a55b85cbe76f584fb1ef23dcef0a77b86b",
    "tests3": "c4b4d8e0ea3d978c49d1e6a985d427164858b71ec980153c4526ed0c398f43b9",
    "tests7": "aeb9569589c809b1a563c0b163173e8cf980a6a4028cb7c210f19c181b56999a",
    "tests9": "857820f088506a6d20ea6acefbf19c0a6c4de87a39b24988878066397516b36f",
    "adoption01": "b2aba05bd1d832f73a0c6103b3c8b151b283bab7c56887274d81f3a062c4963e",
}


def fetch(directory, name, expected):
    path = directory/(name+".dat")
    if path.exists():
        data = path.read_bytes()
    else:
        with urlopen(ROOT_URL+path.name, timeout=60) as f:
            data = f.read(1048577)
    if sha256(data).hexdigest() != expected:
        raise ValueError("WPT input does not match pinned revision")
    if not path.exists():
        path.write_bytes(data)
    return data.decode()


def clean(value):
    return "".join(value.split())


def cases(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, digest in SOURCES.items():
        source = fetch(directory, name, digest)
        for i, block in enumerate(re.split(r"(?m)^#data\n", source)[1:], 1):
            html, _, tail = block.partition("\n#errors\n")
            mode, _, dom = tail.partition("\n#document\n")
            if not html or "#document-fragment" in mode or "#script" in mode:
                continue
            if "<script" in html.lower() or "|   <head>\n|   <body>\n" not in dom:
                continue
            if re.search(r"<(noscript|title|style|template|iframe|object|script|input|select|button)>", dom):
                continue
            # Only text-only lines in the expected tree have a simple
            # interpretation. A continued string may include literal LF.
            lines = dom.splitlines()
            if any(line and not line.startswith("| ") for line in lines):
                continue
            texts = [m[1] for line in lines if (m := re.fullmatch(r'\| +"(.*)"', line))]
            expected = clean("".join(texts))
            if expected:
                yield f"{name}/{i}", html.encode(), expected


def project(data, servo):
    if servo:
        page = servo.page(data, 4096)
        try:
            # Skip the guest's Lumen title in headless projections.
            return clean(page.text().partition("\n")[2])
        finally:
            page.close()
    doc = document(42, data)
    try:
        return clean(Page(doc, 4096).text())
    finally:
        doc.close()


def measure(inputs, servo):
    totals, failures = Counter(), {}
    for key, text, expected in inputs:
        try:
            result = "match" if project(text, servo) == expected else "different"
        except Invalid:
            result = "declined"
        totals[result] += 1
        if result != "match":
            failures[key] = result
    return dict(count=len(inputs), totals=dict(totals), failures=failures)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, default=ROOT/"build/wpt")
    cli.add_argument("--lane", choices=("core", "servo", "both"), default="both")
    args = cli.parse_args()
    inputs = tuple(cases(args.cache))
    results = {"revision": REVISION}
    if args.lane != "servo":
        results["core"] = measure(inputs, None)
    if args.lane != "core":
        with Servo() as app:
            results["servo"] = measure(inputs, app)
    print(json.dumps(results, sort_keys=True))

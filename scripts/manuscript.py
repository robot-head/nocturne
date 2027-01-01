#!/usr/bin/env python3
"""Rebuild the supplied monograph and check its static reader."""
import argparse
import html
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "nocturne-vesper-os-manuscript.typ"
UPLOAD = ROOT / "nocturne_vesper_os_manuscript_typ_v2.txt"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def check_contents(text):
    original = html.unescape(UPLOAD.read_text())
    code = r"```.*?```"
    require(re.findall(code, text, re.S) == re.findall(code, original, re.S),
            "a manuscript code listing changed")
    banner = (ROOT / "brand/boot.txt").read_text("ascii")
    require(len(banner.splitlines()) == 13 and banner.endswith("\n")
            and all(c == "\n" or " " <= c <= "~" for c in banner), "invalid serial banner")
    require('raw(' + json.dumps(banner.rstrip("\n")) + ', lang: "conduit")' in text,
            "Conduit and serial cards differ")
    keys = re.findall(r'#bib-item\(\s*"([^"]+)"', text)
    references = re.findall(r'^  "([^"]+)": [0-9]+,$', text, re.M)
    require(keys == references and len(set(keys)) == len(keys), "invalid reference registry")
    return len(keys)


def table_of_contents(text, pages):
    # Only match body headings, ignoring the indented outline and page labels.
    toc = []
    count = 0
    prior = 0
    for depth, title in re.findall(r"^(={1,2}) (.+?) <(?:ch|part)-\d+>$", text, re.M):
        if depth == "=":
            heading = html.escape(title.replace(" — ", " · "))
            toc.append([f'    <article class="part"><h3>{heading}</h3>'])
            continue
        number, name = title.split(". ", 1)
        count += 1
        require(str(count) == number, "chapters are out of order")
        hits = [i for i, p in enumerate(pages, 1)
                if i >= prior and re.search("^" + re.escape(title[:24]), p, re.M)]
        require(len(hits) == 1, f"missing or ambiguous chapter {number} in PDF")
        prior = hits[0]
        toc[-1].append(f'<a class="chapter" href="nocturne.pdf#page={prior}">'
                       f'<span>{count:02}</span><span>{html.escape(name)}</span><span>↗</span></a>')
    require(toc and count > 0, "empty outline")
    return "\n".join("".join(part) + "</article>" for part in toc), count


def check_or_write(path, data, write):
    if write:
        path.write_bytes(data)
    else:
        require(path.read_bytes() == data, f"{path.name} is stale")


def build(work, write):
    text = SOURCE.read_text()
    references = check_contents(text)
    pdf = work / "nocturne.pdf"
    cmd = ["typst", "compile", "--ignore-system-fonts"]
    subprocess.run([*cmd, SOURCE, pdf], check=True)
    check_or_write(ROOT / pdf.name, pdf.read_bytes(), write)
    start = text.index("#let nocturne-emblem(")
    end = text.index("// End Nocturne emblem.", start)
    mark = work / "emblem.typ"
    mark.write_text("#set page(width: 128pt, height: 128pt, margin: 0pt, fill: none)\n"
                    + text[start:end] + "#nocturne-emblem(size: 128pt)\n")
    svg = work / "mark.svg"
    subprocess.run([*cmd, mark, svg], check=True)
    check_or_write(ROOT / "brand/nocturne.svg", svg.read_bytes(), write)
    if write:
        subprocess.run(["pdftoppm", "-png", "-r", "100", "-singlefile", "-f", "1",
                        "-l", "1", pdf, ROOT / "cover"], check=True)
    layout = subprocess.check_output(["pdftotext", "-layout", pdf, "-"], text=True)
    pages = layout.rstrip("\f").split("\f")
    toc, chapters = table_of_contents(text, pages)
    path = ROOT / "index.html"
    site = path.read_text()
    a = site.index('    <article class="part">')
    b = site.index("\n  </div></section>", a)
    site = site[:a] + toc + site[b:]
    for number, word in [(len(pages), "pages"), (chapters, "chapters"), (references, "references")]:
        site = re.sub(r"\d+ " + word, f"{number} {word}", site)
    check_or_write(path, site.encode(), write)
    stats = f"{len(pages)} pages, {chapters} chapters, {references} reference entries"
    path = ROOT / "README.md"
    readme = re.sub(r"\d+ pages, \d+ chapters, \d+ reference entries", stats, path.read_text())
    check_or_write(path, readme.encode(), write)
    print(stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="refresh tracked outputs")
    with tempfile.TemporaryDirectory() as scratch:
        build(Path(scratch), parser.parse_args().write)

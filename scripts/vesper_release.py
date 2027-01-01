"""Install the published Linux toolchain corresponding to an exact Vesper revision."""
import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/robot-head/vesper"
TAG = re.compile(r"wave-[1-9][0-9]*(?:-[0-9a-f]{7,40})?")


@dataclass(frozen=True)
class Release:
    revision: str
    tag: str
    sha256: str

    def __post_init__(self):
        if not (re.fullmatch("[0-9a-f]{40}", self.revision) and TAG.fullmatch(self.tag)
                and re.fullmatch("[0-9a-f]{64}", self.sha256)):
            raise ValueError("invalid Vesper release metadata")

    @property
    def folder(self):
        return f"vesper-{self.tag}-x86_64-linux"


def published(refs):
    table = dict((ref, sha) for sha, ref in (line.split() for line in refs.splitlines()))
    revision = table["refs/heads/main"]
    tags = [k[10:] for k, v in table.items() if v == revision and k.startswith("refs/tags/")
            and TAG.fullmatch(k[10:])]
    if len(tags) != 1:
        raise ValueError(f"no unique published wave at Vesper main {revision}. "
                         "Retry after publication or use --locked for the recorded release.")
    return revision, tags[0]


def checksum(data, filename):
    matches = [row[0] for line in data.splitlines()
               if len(row := line.split()) == 2 and row[1] == filename]
    if len(matches) != 1 or not re.fullmatch("[0-9a-f]{64}", matches[0]):
        raise ValueError(f"missing or ambiguous checksum for {filename}")
    return matches[0]


def download(tag, filename, path):
    subprocess.run(["curl", "--proto", "=https", "--proto-redir", "=https", "-fsSL",
                    "--retry", "3", "--connect-timeout", "30", "--max-time", "600",
                    "-o", path, f"{REPO}/releases/download/{tag}/{filename}"], check=True)


def resolve(locked):
    pin = Release(**json.loads((ROOT/"tools/vesper-linux.json").read_text()))
    if locked:
        if pin.revision != (ROOT/"tools/vesper.rev").read_text().strip():
            raise ValueError("Linux release pin disagrees with tools/vesper.rev")
        return pin
    refs = subprocess.check_output(["git", "ls-remote", "--refs", REPO+".git",
                                    "refs/heads/main", "refs/tags/wave-*"], text=True, timeout=90)
    revision, tag = published(refs)
    if revision == pin.revision:
        if tag != pin.tag:
            raise ValueError("unexpected release tag for pinned revision")
        return pin
    with TemporaryDirectory() as tmp:
        sums = Path(tmp)/"SHA256SUMS"
        download(tag, sums.name, sums)
        digest = checksum(sums.read_text("ascii"), f"vesper-{tag}-x86_64-linux.tar.xz")
    return Release(revision, tag, digest)


def extract(archive, dest, release):
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != release.sha256:
            raise ValueError("Vesper archive checksum mismatch")
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode="r|xz") as bundle:
            for entry in bundle:
                path = Path(entry.name)
                if (not path.parts or path.parts[0] != release.folder or ".." in path.parts
                        or not (entry.isfile() or entry.isdir())):
                    raise ValueError("unsafe Vesper release entry")
                bundle.extract(entry, dest, filter="data")
    return dest/release.folder


def install(release, cache):
    output = cache/f"{release.folder}-{release.sha256}"
    tool = output/"vesper"
    if not tool.exists():
        cache.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=cache) as tmp:
            archive = Path(tmp)/(release.folder+".tar.xz")
            download(release.tag, archive.name, archive)
            folder = extract(archive, Path(tmp), release)
            for name in ("vesper", "vesper-semver"):
                if not os.access(folder/name, os.X_OK):
                    raise ValueError(f"missing executable {name} in {release.tag}")
            try:
                folder.rename(output)
            except OSError:
                if not tool.exists():  # Another installer may have finished first.
                    raise
    subprocess.run([tool, "--version"], check=True, stdout=sys.stderr)
    return tool


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--locked", action="store_true")
    args = parser.parse_args()
    if (platform.system(), platform.machine()) != ("Linux", "x86_64"):
        parser.error("the published toolchain installer requires Linux x86-64")
    release = resolve(args.locked)
    print(f"Vesper {release.tag} at {release.revision} (sha256 {release.sha256})", file=sys.stderr)
    base = Path(os.environ.get("XDG_CACHE_HOME", Path.home()/".cache"))/"nocturne"
    print(install(release, Path(os.environ.get("NOCTURNE_CACHE", base)).resolve()))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError, tarfile.TarError) as exc:
        sys.exit(f"Vesper release installation failed: {exc}")

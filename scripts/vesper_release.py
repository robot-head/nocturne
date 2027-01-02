"""Install the published toolchain for this host and an exact Vesper revision."""
import argparse
from dataclasses import asdict, dataclass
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
class Host:
    target: str
    label: str
    pin: str


def host():
    system, machine = platform.system(), platform.machine()
    if system == "Linux" and machine == "x86_64":
        return Host("x86_64-linux", "Linux x86-64", "vesper-linux.json")
    if system == "Darwin" and machine in ("arm64", "aarch64"):
        return Host("aarch64-macos", "macOS arm64", "vesper-macos.json")
    raise ValueError("the published toolchain installer requires Linux x86-64 or Apple Silicon macOS")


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
        return f"vesper-{self.tag}-{host().target}"


def ancestors(revision):
    """Fetch only recent commit headers and follow main's first-parent history."""
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("invalid Vesper main revision")
    with TemporaryDirectory() as tmp:
        subprocess.run(["git", "init", "--bare", "--quiet", tmp], check=True)
        subprocess.run(["git", "fetch", "--quiet", "--filter=tree:0", "--no-tags",
                        "--depth=64", REPO+".git", revision], cwd=tmp, check=True, timeout=120)
        return subprocess.check_output(["git", "rev-list", "--first-parent", revision],
                                       cwd=tmp, text=True, timeout=30).splitlines()[1:]


def published(refs, *, pending_pin=None, rebuild=None):
    table = dict((ref, sha) for sha, ref in (line.split() for line in refs.splitlines()))
    revision = table.get("refs/heads/main", "")
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("missing Vesper main revision")
    waves = {k[10:]: v for k, v in table.items() if k.startswith("refs/tags/") and TAG.fullmatch(k[10:])}
    if rebuild is not None:
        target = waves.get(rebuild)
        if not target or not re.fullmatch("[0-9a-f]{40}", target):
            raise ValueError("expected a published Vesper wave tag")
        if target != revision and target not in ancestors(revision):
            raise ValueError("rebuild wave is outside recent Vesper main history")
        if list(waves.values()).count(target) != 1:
            raise ValueError("ambiguous rebuild tag")
        return target, rebuild
    tags = [tag for tag, sha in waves.items() if sha == revision]
    if not tags and pending_pin and waves.get(pending_pin.tag) == pending_pin.revision:
        # Consecutive waves can be in flight together. Stay on main, stop
        # at the first tagged ancestor and never go below the checked pin.
        for parent in ancestors(revision):
            matches = [tag for tag, sha in waves.items() if sha == parent]
            if not matches:
                continue
            if len(matches) != 1 or int(matches[0].split("-")[1]) < int(pending_pin.tag.split("-")[1]):
                raise ValueError("ambiguous or outdated release on Vesper main")
            notice = (f"Vesper main {revision} is awaiting publication. Using the latest published "
                      f"release {matches[0]} at {parent}.")
            print(notice, file=sys.stderr)
            if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
                with open(summary, "a", encoding="utf-8") as stream:
                    print("> **Publication pending**", notice, file=stream)
            return parent, matches[0]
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


def resolve(locked, *, published_parent=False, rebuild=None):
    platform_host = host()
    pin = Release(**json.loads((ROOT/"tools"/platform_host.pin).read_text()))
    if pin.revision != (ROOT/"tools/vesper.rev").read_text().strip():
        raise ValueError(f"{platform_host.label} release pin disagrees with tools/vesper.rev")
    if locked:
        return pin
    refs = subprocess.check_output(["git", "ls-remote", "--refs", REPO+".git",
                                    "refs/heads/main", "refs/tags/wave-*"], text=True, timeout=90)
    revision, tag = published(refs, pending_pin=pin if published_parent else None, rebuild=rebuild)
    if revision == pin.revision or tag == pin.tag:
        if (revision, tag) != (pin.revision, pin.tag):
            raise ValueError("release tag disagrees with pinned revision")
        return pin
    with TemporaryDirectory() as tmp:
        sums = Path(tmp)/"SHA256SUMS"
        download(tag, sums.name, sums)
        digest = checksum(sums.read_text("ascii"), f"vesper-{tag}-{platform_host.target}.tar.xz")
    return Release(revision, tag, digest)


def read_selection(data):
    spec = json.loads(data)
    if (not isinstance(spec, dict) or set(spec) != {"revision", "tag", "sha256"}
            or not all(isinstance(v, str) for v in spec.values())):
        raise ValueError("invalid release selection")
    release = Release(**spec)
    pin = resolve(True)
    if (release.revision == pin.revision or release.tag == pin.tag) and release != pin:
        raise ValueError("release selection conflicts with local pin")
    return release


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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--locked", action="store_true")
    mode.add_argument("--published", action="store_true",
                      help="select the newest release on main while a wave is being published")
    mode.add_argument("--rebuild", metavar="TAG",
                      help="reproduce a published wave from the recent first-parent history of main")
    mode.add_argument("--selection", help="install the validated release JSON from the CI resolver")
    parser.add_argument("--print-selection", action="store_true", help="resolve without installing")
    args = parser.parse_args()
    if args.selection is not None:
        release = read_selection(args.selection)
    else:
        release = resolve(args.locked, published_parent=args.published, rebuild=args.rebuild)
    print(f"Vesper {release.tag} at {release.revision} for {host().label} "
          f"(sha256 {release.sha256})", file=sys.stderr)
    if args.print_selection:
        print(json.dumps(asdict(release), separators=(",", ":")))
        return
    base = Path(os.environ.get("XDG_CACHE_HOME", Path.home()/".cache"))/"nocturne"
    print(install(release, Path(os.environ.get("NOCTURNE_CACHE", base)).resolve()))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError, tarfile.TarError) as exc:
        sys.exit(f"Vesper release installation failed: {exc}")

"""Materialize and check Nocturne's offline Loom catalog and source inventory."""
import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import tomllib

from blake3 import blake3
from proof_gate import file_id, read_report
from rv64 import ROOT, VESPER

NAME = "@nocturne/distribution"
PINNED = {".ves", ".vsys", ".vpkg", ".a", ".o", ".S", ".c", ".h", ".ld", ".wat"}
TABLES = {"package", "dependencies", "vsys", "embed", "lints", "verify"}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def has_ffi(ceiling):
    return any(x.startswith("Ffi[") for x in ceiling)


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()+b"\n"


def local_files(root):
    for base, dirs, files in os.walk(root):
        here = Path(base)
        if here == root:
            dirs[:] = [d for d in dirs if d not in (".git", "build")]
        for item in dirs:
            check(not (here/item).is_symlink(), f"linked source directory {here/item}")
        for item in files:
            path = here/item
            if (item == "Loom.toml" and here != root or item == "Anvil.toml"
                    or here == root/"nucleus/abi" and path.suffix == ".json"
                    or path.suffix in PINNED or item.endswith(".ves.in")):
                check(not path.is_symlink() and path.is_file(), f"nonregular source {path}")
                yield path


@dataclass(frozen=True)
class Package:
    folder: Path
    manifest: dict

    @property
    def name(self):
        return self.manifest["package"]["name"]

    @property
    def ceiling(self):
        return sorted(self.manifest["package"]["capability_ceiling"])

    @property
    def dependencies(self):
        return self.manifest.get("dependencies", {})


class Workspace:
    def __init__(self, root):
        self.root = root.resolve(strict=True)
        self.vendor = (self.root/"build/vesper").resolve(strict=True)
        pin = self.root/"tools/vesper.rev"
        self.revision = pin.read_text().strip()
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.vendor, text=True)
        check(head.strip() == self.revision, "wrong Vesper revision")
        self.packages, self.files = {}, set(local_files(self.root)) | {pin}
        # Loom resolves the permissions of complete linked closures. The
        # compiler separately checks each source ceiling in its own package.
        self.closures = {}
        dirs = sorted(path.parent for path in self.files if path.name == "Loom.toml")
        for folder in dirs:
            self.visit(folder, ())
        check(self.packages, "empty distribution")
        check(NAME not in self.packages, "distribution name already claimed")

    def location(self, path):
        if path.is_relative_to(self.vendor):
            return "vesper/"+path.relative_to(self.vendor).as_posix()
        check(path.is_relative_to(self.root), f"path leaves workspace {path}")
        return "nocturne/"+path.relative_to(self.root).as_posix()

    def visit(self, folder, parents):
        ext = folder.is_relative_to(self.vendor/"packages")
        check(ext or folder.is_relative_to(self.root) and not folder.is_relative_to(self.root/"build"),
              f"unexpected package directory {folder}")
        path = folder/"Loom.toml"
        check(path.resolve(strict=True) == path, f"linked manifest {path}")
        data = tomllib.loads(path.read_text())
        check(data.keys() <= TABLES, f"unsupported manifest table in {path}")
        item = Package(folder, data)
        name = item.name
        check(name not in parents, f"cycle through {name}")
        if name in self.packages:
            check(self.packages[name].folder == folder, f"duplicate package {name}")
            return name
        prefix = ("@vesper/", "@vesper-std/") if ext else "@nocturne/"
        check(name.startswith(prefix), f"unowned namespace {name}")
        check(data["package"]["edition"] == "2026", f"unsupported edition {name}")
        check(data["package"]["version"] == "0.1.0", f"review package version {name}")
        check(len(set(item.ceiling)) == len(item.ceiling), f"duplicate capability {name}")
        if name == "@nocturne/nucleus":
            check(not item.ceiling and not item.dependencies, "Nucleus must have an empty ceiling")
            suite = folder/"tests/Anvil.toml"
            if suite.exists():
                check(tomllib.loads(suite.read_text()) == {
                    "test-sandbox": {"test_capability_ceiling": []}},
                    "Nucleus consumer tests require an empty sandbox")
        self.packages[name] = item
        self.files.add(path)
        for sub in ("src", "data"):
            base = folder/sub
            check(not base.is_symlink(), f"linked package directory {base}")
            for source in base.rglob("*"):
                check(not source.is_symlink(), f"linked input {source}")
                if source.is_file() and (sub == "data" or source.suffix in PINNED):
                    self.files.add(source)
        objects = data["package"].get("objects", [])
        if objects and not ext:
            check(isinstance(objects, list) and has_ffi(item.ceiling),
                  f"ungranted native source in {name}")
            for value in objects:
                source = folder/value
                check(not Path(value).is_absolute() and source.resolve(strict=True) == source
                      and source.is_relative_to(folder) and source.is_file()
                      and source.suffix in (".c", ".S", ".o", ".a"),
                      f"invalid native source in {name}")
                self.files.add(source)
        for value in data.get("embed", {}).values():
            source = (folder/value).resolve(strict=True)
            check(source.is_relative_to(self.vendor/"packages" if ext else folder),
                  f"invalid embedded file in {name}")
            self.files.add(source)
        for key, value in data.get("vsys", {}).items():
            check(value.keys() == {"path"}, f"review foreign binding {key}")
            source = (folder/value["path"]).resolve(strict=True)
            check(source.is_relative_to(folder) and source.suffix == ".vsys",
                  f"invalid foreign path in {name}")
            modules = re.findall(r"^sys module (\w+) capability (\w+);", source.read_text(), re.M)
            check(len(modules) == 1 and modules[0][0] == key and
                  "Ffi["+modules[0][1]+"]" in item.ceiling, f"ungranted foreign binding {key}")
            self.files.add(source)
        for dep, edge in item.dependencies.items():
            check(type(edge) is dict and edge.keys() == {"version", "path"}
                  and edge["version"] == "^0.1" and not Path(edge["path"]).is_absolute(),
                  f"unsupported dependency {name} -> {dep}")
            child = (folder/edge["path"]).resolve(strict=True)
            check(self.visit(child, parents+(name,)) == dep, f"dependency name mismatch {dep}")
        closure = set(item.ceiling)
        for dep in item.dependencies:
            closure.update(self.closures[dep])
        self.closures[name] = sorted(closure)
        check(not item.manifest["package"].get("forbid_unsafe_ffi", False)
              or not has_ffi(closure), f"forbidden foreign dependency in {name}")
        return name

    def catalog(self):
        items = []
        for name, entry in sorted(self.packages.items()):
            closure = self.closures[name]
            manifest = dict(package=dict(entry.manifest["package"],
                                         capability_ceiling=closure,
                                         forbid_unsafe_ffi=not has_ffi(closure)))
            if "vsys" in entry.manifest:
                manifest["vsys"] = entry.manifest["vsys"]
            if entry.dependencies:
                manifest["dependencies"] = {
                    dep: dict(edge, effects=self.closures[dep])
                    for dep, edge in sorted(entry.dependencies.items())}
            items.append(manifest)
        return encode(dict(schema_version=1, packages=items, system_packages=[]))

    def inventory(self):
        rows = []
        by_directory = {p.folder: p for p in self.packages.values()}
        for path in sorted(self.files, key=self.location):
            row = dict(path=self.location(path), blake3=file_id(path))
            if path.name == "Loom.toml":
                entry = by_directory[path.parent]
                row.update(package=entry.name, ceiling=entry.ceiling)
            rows.append(encode(row))
        return b"".join(rows)

    def compare_source_grants(self, baseline):
        # A dependency can already require a capability that a client does
        # not have in its own source. Increasing the client's direct ceiling
        # then leaves its linked closure unchanged.
        original = read_report(baseline.read_bytes())
        manifests = [p["manifest"]["package"] for p in original["packages"]]
        root, = [p for p in manifests if p["name"] == NAME]
        old = baseline.with_name("Loom.sources").read_bytes()
        check(root["version"] == "0.1.0+blake3."+blake3(old).hexdigest(), "bad baseline inventory")
        authorities = {}
        for line in old.splitlines():
            row = read_report(line)
            if "package" in row:
                name = row["package"]
                check(name not in authorities, "duplicate baseline authority")
                authorities[name] = set(row["ceiling"])
        check(set(authorities) == {p["name"] for p in manifests}-{NAME},
              "incomplete baseline authorities")
        for name, entry in self.packages.items():
            if name in authorities:
                more = set(entry.ceiling)-authorities[name]
                check(not more, f"capability_escalation in source {name} {sorted(more)}")

    def verify_selection(self, selected, manifest):
        expected = set(self.packages) | {NAME}
        entries = {row["manifest"]["package"]["name"]: row["manifest"]
                   for row in selected["packages"]}
        check(len(selected["packages"]) == len(entries) and entries.keys() == expected
              and selected["system_packages"] == [], "unexpected package selection")
        distribution = tomllib.loads(manifest.decode())
        for name, entry in entries.items():
            header = entry["package"]
            root = name == NAME
            origin = distribution if root else self.packages[name].manifest
            ceiling = origin["package"]["capability_ceiling"] if root else self.closures[name]
            check(header["version"] == origin["package"]["version"]
                  and sorted(header["capability_ceiling"]) == ceiling
                  and header["forbid_unsafe_ffi"] is (not has_ffi(ceiling)),
                  f"incorrect locked permissions for {name}")
            edges = origin.get("dependencies", {})
            check(entry["dependencies"].keys() == edges.keys(), f"wrong dependencies for {name}")
            for dep, edge in entry["dependencies"].items():
                check(sorted(edge["effects"]) == self.closures[dep]
                      and edge.get("path") == edges[dep].get("path")
                      and edge["version"] == edges[dep]["version"] and not edge["optional"],
                      f"unexpected dependency grant {name} -> {dep}")
        return entries

    def distribution(self, inventory):
        # The root has no tools or executable entry point. Its SemVer build
        # metadata binds the source set without inventing registry signatures.
        digest = blake3(inventory).hexdigest()
        authorities = sorted({cap for item in self.packages.values() for cap in item.ceiling})
        headers = ["# Generated by scripts/loom.py from the distribution entry points.",
                   "# The build metadata is the BLAKE3 digest of Loom.sources.",
                   "[package]", f'name = "{NAME}"', f'version = "0.1.0+blake3.{digest}"',
                   'edition = "2026"', f"capability_ceiling = {json.dumps(authorities)}",
                   f"forbid_unsafe_ffi = {str(not has_ffi(authorities)).lower()}",
                   "", "[dependencies]"]
        indirect = {dep for pkg in self.packages.values() for dep in pkg.dependencies}
        for name in sorted(self.packages.keys()-indirect):
            check(name.startswith("@nocturne/"), "disconnected upstream package")
            grant = json.dumps(self.closures[name])
            headers.append(f'"{name}" = {{ version = "=0.1.0", effects = {grant} }}')
        return ("\n".join(headers)+"\n").encode()


def run(name, args, cwd):
    standalone = os.environ.get("VESPER_"+name.upper())
    cmd = [standalone] if standalone else [VESPER, name]
    result = subprocess.run([*cmd, *args], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=3600)
    if result.returncode:
        # JSON carries stable failure kinds even when the human diagnostic
        # omits them. Never silently accept an invocation that wrote no report.
        raise ValueError((result.stdout or result.stderr)[:1600].decode(errors="replace"))
    return read_report(result.stdout)


def resolve(folder, *, locked=False, baseline=None):
    args = ["Loom.toml", "--catalog", "catalog.json", "--json"]
    if locked:
        args += ["--locked", "--lockfile", "Loom.lock"]
    else:
        args += ["-o", "Loom.lock"]
        if baseline is not None:
            args += ["--baseline", baseline]
    answer = run("resolve", args, folder)
    check(answer["status"] == ("locked" if locked else "resolved"), "unknown resolution result")
    solution = read_report((folder/"Loom.lock").read_bytes())
    check(answer["solution"] == solution, "resolution and lock disagree")
    return solution


def verify_bom(document, entries):
    check(document["bomFormat"] == "CycloneDX" and document["specVersion"] == "1.6",
          "unknown SBOM format")
    refs = {row["name"]: row["bom-ref"] for row in document["components"]}
    check(refs.keys() == entries.keys() and len(refs) == len(document["components"])
          and len(refs) == len(set(refs.values())), "SBOM inventory mismatch")
    edges = {row["ref"]: row["dependsOn"] for row in document["dependencies"]}
    check(edges.keys() == set(refs.values()) and len(edges) == len(document["dependencies"]),
          "SBOM dependency mismatch")
    for row in document["components"]:
        name = row["name"]
        entry = entries[name]
        check(row["version"] == entry["package"]["version"]
              and sorted(edges[refs[name]]) == sorted(refs[d] for d in entry["dependencies"]),
              f"SBOM does not match lock for {name}")


def materialize(root, *, write=False, sbom=None, baseline=None):
    workspace = Workspace(root)
    if baseline is not None:
        check(write, "a permission baseline applies only to fresh resolution")
        baseline = baseline.resolve(strict=True)
        workspace.compare_source_grants(baseline)
    inventory = workspace.inventory()
    manifest = workspace.distribution(inventory)
    files = {"Loom.sources": inventory, "Loom.toml": manifest}
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name, content in files.items():
            if not write:
                check((root/name).read_bytes() == content, f"stale {name}, review the distribution")
            (folder/name).write_bytes(content)
        (folder/"catalog.json").write_bytes(workspace.catalog())
        if write:
            resolve(folder, baseline=baseline)
        else:
            (folder/"Loom.lock").write_bytes((root/"Loom.lock").read_bytes())
        selected = resolve(folder, locked=True)
        found = workspace.verify_selection(selected, manifest)
        files["Loom.lock"] = (folder/"Loom.lock").read_bytes()
        if sbom:
            document = run("sbom", ["Loom.lock"], folder)
            verify_bom(document, found)
            with sbom.open("xb") as target:
                target.write(encode(document))
        if write:
            # Stage on the destination filesystem. A partially replaced
            # inventory always fails verification against the lock.
            with TemporaryDirectory(dir=root) as tmpout:
                for name, content in files.items():
                    (Path(tmpout)/name).write_bytes(content)
                for name in files:
                    os.replace(Path(tmpout)/name, root/name)
    return dict(packages=len(found), files=len(workspace.files),
                blake3=blake3(inventory).hexdigest(), vesper=workspace.revision)


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("--write", action="store_true", help="refresh all three distribution files")
    cli.add_argument("--baseline", type=Path, help="reject an increase in declared capabilities")
    cli.add_argument("--sbom", type=Path, help="write a new CycloneDX document")
    args = cli.parse_args()
    if args.baseline and not args.write:
        cli.error("--baseline applies to fresh resolution only")
    baseline = args.baseline.resolve(strict=True) if args.baseline else None
    print(json.dumps(materialize(ROOT, write=args.write, sbom=args.sbom, baseline=baseline),
                     sort_keys=True))


if __name__ == "__main__":
    main()

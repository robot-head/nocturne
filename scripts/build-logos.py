"""Build Vesper's unmodified Logos driver with its extended timeout profile."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

from rv64 import ROOT


def build():
    subprocess.run(["sh", "scripts/vesper-source.sh"], cwd=ROOT, check=True)
    checkout = (ROOT/"build/vesper").resolve(strict=True)
    subprocess.run(["git", "diff", "--exit-code", "--quiet", "HEAD", "--", "crates/vesper-oracles",
                    "tools/logos42", "tools/resource-model42", "lean", "Cargo.lock"],
                   cwd=checkout, check=True)
    environment = dict(os.environ)
    environment.setdefault("CARGO_TARGET_DIR", str(ROOT/"build/oracles"))
    cmd = ["cargo", "build", "--locked", "-p", "vesper-oracles", "--bin", "logos42",
           "--message-format=json-render-diagnostics"]
    logs = subprocess.check_output(cmd, cwd=checkout, env=environment)
    imports = {"serde", "serde_json", "blake3", "rustix"}
    search, libs = set(), {}
    for line in logs.splitlines():
        row = json.loads(line)
        if row["reason"] == "compiler-artifact":
            lib = row["target"]["name"]
            for name in row["filenames"]:
                path = Path(name)
                if path.suffix in (".so", ".dylib", ".rlib"):
                    search.add("dependency="+str(path.parent))
                if lib in imports and path.suffix == ".rlib":
                    if lib in libs and libs[lib] != name:
                        raise ValueError("ambiguous oracle dependency")
                    libs[lib] = name
        elif row["reason"] == "build-script-executed":
            search.update(row["linked_paths"])
    if libs.keys() != imports:
        raise ValueError("incomplete oracle build")
    destination = ROOT/"build/nocturne-logos"
    with tempfile.TemporaryDirectory(dir=destination.parent) as scratch:
        output = Path(scratch)/destination.name
        cmd = ["rustc", "--edition=2024", "--crate-name=nocturne_logos", "tools/LogosBudget.rs",
               "-o", output]
        for path in sorted(search):
            cmd.extend(("-L", path))
        for lib, path in sorted(libs.items()):
            cmd.extend(("--extern", lib+"="+path))
        subprocess.run(cmd, cwd=ROOT, check=True)
        os.replace(output, destination)
    return destination


if __name__ == "__main__":
    print(build())

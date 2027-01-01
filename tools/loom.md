# Offline release checks

Use the Vesper revision in `tools/vesper.rev` and its matching resolve
and sbom companions. The following commands run from the repository root.

```sh
sh scripts/vesper-source.sh
python3 scripts/loom.py
python3 scripts/loom.py --sbom build/release.cdx.json
```

The last command creates a new CycloneDX 1.6 document. It refuses an
existing output path. These checks use a private temporary catalog from
the workspace and its reachable Vesper sources. They never query a registry.
The lock must pass Vesper's locked resolution. Distribution checks then
compare the set of package names, versions, effects, dependency edges and
foreign restrictions with the catalog. The SBOM must have exactly one
component per selected package and the same dependency graph.

After changing a Vesper input, refresh and review all three files together.

```sh
python3 scripts/loom.py --write --baseline Loom.lock
git diff -- Loom.toml Loom.sources Loom.lock
sh scripts/test-loom.sh
```

Keep the baseline lock and its matching `Loom.sources` in the same folder.
An increase in the direct permissions of a preexisting package is rejected,
even when another linked dependency already had the same capability.
Vesper separately checks linked authority against the previous lock.
Review the grants of new packages and any intentional authority change.
Use `--write` without a baseline to create a new permission baseline.

## What the release binds

* `Loom.toml` is a release root. Every source package with no incoming
  edge is a direct dependency. A catalog entry's linked ceiling is the
  union of the package's own ceiling and its dependencies' ceilings.
  Each dependency gets the effects for its own closure. Foreign calls
  remain forbidden in every linked set without a declared foreign effect.
  This inventory gives the running system no new permission.
* `Loom.sources` contains one sorted JSON record per file with a relative
  path and a BLAKE3 digest. Each package manifest also records its name
  and direct ceiling. It covers local Vesper code, tests and templates,
  Loom and Anvil manifests, package data and embeds, foreign declarations,
  C, assembly, linker scripts, WAT, native archives, objects, checked-in
  packages, boot ABI snapshots, the Vesper revision, and reachable Vesper
  package manifests and source inputs. A local package that declares
  `objects` needs a foreign grant and package-local native inputs. The
  executable cache also fingerprints those inputs and private headers.
  The local build directory and Git
  metadata are excluded. Path dependencies must resolve to the declared
  package in this workspace or in the pinned Vesper tree.
* The release version in `Loom.lock` includes the digest of that exact
  inventory. Changing a source byte, grant or dependency requires a
  matching new lock. The trusted copy is the reviewed Git revision.

This is a Vesper dependency inventory. Host tools and dynamically produced
artifacts have separate build and verification paths. For example,
[Astral](../astral/) checks signed installation inputs. The SBOM describes
the declared graph and makes no claim about the software installed on a
machine. The root project and its lock are separate from a Crucible
workspace's own signed sysroot.

## Consumer suites

Run `sh scripts/test-anvil.sh` to build a separate consumer of the public
Nucleus API. Its [Anvil sandbox](../nucleus/tests/Anvil.toml) has an
empty capability ceiling. The wrapper requests all required capabilities
and checks the JUnit suite list against the source files, rejecting skipped
or missing suites. These evaluator checks cover boot extents, syscall tags
and fixed-point deadline conversion. The separate QEMU tests exercise
privileged code.

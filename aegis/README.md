# Aegis

## Import a local OCI layout

Use the [Vesper binaries and matching packages](../README.md), the
[proof tools](../proofs/), Rust with the `wasm32-unknown-unknown` target,
Clang with Wasm support and llvm-ar. Tests also use the zstd CLI.
The examples assume the [Astral demo publisher](../astral/#signed-generations)
and a local OCI image layout at `demo/layout`.

~~~sh
sh scripts/test-aegis.sh
bin/astral oci-import demo/layout --arch x86_64 --ref nightly \
  --name @demo/linux --vault demo/keys --key builder > demo/linux.vpkg
bin/astral init demo/linux-store --arch x86_64 --publisher demo/builder.npb
bin/prism --store demo/linux-store astral import < demo/linux.vpkg
bin/prism --store demo/linux-store astral inspect 1
~~~

Use `rv64`, `aarch64` or `x86_64` for `--arch`. Omit `--ref` for a
single matching manifest. A tag selects within that directory. Use
`--ref sha256:…` with the complete digest to pin the input. Verify the
source independently before signing. The command checks consistency
with the local index. It cannot authenticate a registry or the origin
of an unpinned index.

The guest module has no imports. It parses tar headers and expands
plain tar, gzip or zstd from OCI v1 layers. The reactor checks the
Wasm descriptor, memory limits, fuel and compiled image binding. The
host checks descriptor sizes, both sets of SHA-256 digests, Linux
platforms and the final BLAKE3 root. It handles the OCI JSON, PAX
fields, whiteouts and canonical paths in memory. The Wasm receipt
does not establish semantic correctness of the codecs.

The resulting signed `sysroot` has a zero capability ceiling. Linux
permission bits and links are data in the `rootfs` subtree. No
symlink is created on the host. The importer removes special mode
bits and rejects devices, duplicate paths, unresolved hard links,
ambiguous platforms and paths through symlinks. It accepts regular
files, directories, links and a bounded PAX and GNU long-name subset.
The full package includes `oci.json`, the 28-byte `OciCbomWire` and
the read-only Castore tree of 4 KiB extents. The complete root is
signed independently of the short prefix in that wire record.

### Resource requests

Manifest annotations are decimal strings. Unknown Aegis annotations
fail closed. Exposed ports remain descriptive. No network or GPU
authority is issued by the importer.

| Annotation | Default | Accepted |
|---|---:|---|
| `org.nocturne.aegis.region-mib` | 256 | 16–4,096 |
| `org.nocturne.aegis.fuel` | 1,048,576 | 1–16,777,216 |
| `org.nocturne.aegis.tier` | 1 | 1 for a Linux ABI service, 2 for a VM |

The importer accepts up to 128 layers. A blob may use 16 MiB on disk
and 128 MiB expanded. The image has a 256 MiB cumulative expansion
budget and a 128 MiB final file budget. Each layer uses a fresh
Wasmtime store with up to 64 MiB memory, 16,777,216 fuel per call
and a bounded total across calls. A highly compressed layer can hit
the fuel or decoder window limit before the size limit. No registry,
daemon, kernel mount, GPU or network connection is required to import.

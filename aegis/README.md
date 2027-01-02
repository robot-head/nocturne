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

## Running Linux under QEMU

Use a layout with `org.nocturne.aegis.tier` set to `"2"` in the
selected manifest's **annotations**. Sign and import the layout as
above. Give Aegis a trusted, local Linux kernel of the matching ISA
with initramfs, serial console, tmpfs and memfd support built in.
Debian 13 Linux 6.12.117 and static BusyBox 1.37 work on these boards.

| Store architecture | Kernel file | QEMU system emulator | Machine |
|---|---|---|---|
| `x86_64` | x86 bzImage | `qemu-system-x86_64` | q35 |
| `aarch64` | uncompressed Arm64 Image | `qemu-system-aarch64` | virt |
| `rv64` | uncompressed RISC-V Image | `qemu-system-riscv64` with OpenSBI | virt |

~~~sh
bin/aegis inspect --store demo/linux-store 1
bin/aegis read --store demo/linux-store 1 bin/busybox --size 20 | od -tx1
bin/aegis run --store demo/linux-store 1 --kernel demo/bzImage
printf 'from stdin\n' | bin/aegis run --store demo/linux-store 1 \
  --kernel demo/bzImage --entrypoint /bin/busybox --stdin -- cat
~~~

Replace `1` with a complete package root to pin a generation.
`read` faults regular file ranges through the Astral pager. It never
follows guest links. The VM command checks the full signed root,
platform, canonical metadata, file modes and resource requests again.
By default, it runs the OCI entrypoint and command. Arguments after
`--` replace Cmd. `--entrypoint` replaces the executable and clears
the default Cmd. No command
passes through a host shell.

[Crucible-Linux](../atelier/linux/) can additionally bind the build
to a project and kernel lock, and publish edits to an Oxbow directory.

PID 1 is a small static guest adapter built with Zig 0.14.1. The
launcher constructs a new initramfs in a private temporary directory.
It maps no host directory, disk, NIC or GPU. The guest sees the
read-only image, four character devices, a disposable 16 MiB tmpfs
at `/tmp` and the OCI environment. PATH has a guest-only default.
Guest UID and GID zero map to 65534. A numeric user defaults to its
matching GID. Named users and groups use regular files in the image.
PID 1 removes supplemental groups and sets no-new-privileges.

The default caller ceiling is 512 MiB and 4,194,304 fuel units.
Use `--max-memory` and `--max-fuel` to change it. Aegis uses the
requested guest RAM and maps each started 1,048,576 fuel units to a
second of Linux process CPU time. `--timeout` bounds total emulator
wall time between zero and 300 seconds, default 45. Input is empty
unless `--stdin` is set. Each stream is bounded at 1 MiB and buffered
until exit. Pipes carry raw bytes. TTY output goes through Conduit.
The CLI returns the guest status, 128 plus the signal for a terminated
process, or 125 for a launcher failure.

This is a hosted TCG path. It uses an eager copy for VM boot and
relies on the chosen guest kernel, QEMU and the host for confinement.
The CPU limit is per process. It does not establish deterministic
instruction counts or hardware isolation. Tier 1 packages cannot
silently opt into this backend.

To reproduce the boot check with your own matching kernel and static
BusyBox binary, run the following from the repository root. Without
these variables the suite runs the portable checks and skips Linux boot.

~~~sh
AEGIS_ARCH=x86_64 AEGIS_BUSYBOX=demo/busybox AEGIS_KERNEL=demo/bzImage \
  sh scripts/test-aegis.sh
~~~

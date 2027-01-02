# Nocturne

**A Certificate-Checked Modal Framekernel in Vesper**

Experimental implementation and December 2026 architecture monograph. See the [implementation status by chapter](STATUS.md) for what runs in the guest, what runs on a Linux host and how to reproduce the checks.

- **[Read the manuscript website](https://robot-head.github.io/nocturne/)**
- **[Download the latest QEMU and Bochs boot images](https://github.com/robot-head/nocturne/actions/workflows/boot-images.yml)**
- **[Compiled PDF](nocturne.pdf)** — 81 pages, 15 chapters, 102 reference entries
- **[Buildable Typst source](nocturne-vesper-os-manuscript.typ)**
- **[Revised supplied text](nocturne_vesper_os_manuscript_typ_v2.txt)** — byte-for-byte preserved
- **[Original supplied text](nocturne_vesper_os_manuscript_typ.txt)** — byte-for-byte preserved

The revision covers RV64, AArch64 and x86-64, scoped regions, effect handlers, storage and drivers, Vesh and Conduit, Prism, Astral, VesperGlass, Lumen, Atelier and Folio, CXL pods and proof replay. See the [Vesper language repository](https://github.com/robot-head/vesper) for the language context.

## Build and test from Vesper main

On Linux x86-64 use glibc 2.38 or newer, Git, curl, Python 3.12 and a C
toolchain. The [RV64 guide](nucleus/rv64/README.md) lists the assembler
and emulator requirements. The full test suite also needs OVMF and
Binutils for [UEFI boot](nucleus/uefi/), the
[Python dependencies](tools/requirements.txt) and the tools in the
[proof guide](proofs/README.md).

```sh
VESPER=$(sh scripts/build-vesper.sh) || exit 1
export VESPER
sh scripts/test-all.sh
```

The installer resolves [Vesper main](https://github.com/robot-head/vesper/tree/main)
and uses the [published wave](https://github.com/robot-head/vesper/releases)
tagged at that exact commit. It verifies SHA-256 before unpacking the CLI,
standard library and sibling tools. The [recorded revision](tools/vesper.rev)
has separate [Linux x86-64](tools/vesper-linux.json) and
[macOS arm64](tools/vesper-macos.json) archive checksums. For newer waves the
installer reads the matching release's `SHA256SUMS`. If publication is still
pending, use `sh scripts/build-vesper.sh --locked` to explicitly select the
recorded release. Set `NOCTURNE_CACHE` to change the cache directory.

For development on Apple Silicon use a native arm64 Python 3.12
environment, Git, curl and the Xcode command line tools. The same
`sh scripts/build-vesper.sh` command selects the macOS binary. Check the
compiler with `"$VESPER" check nucleus` after exporting its path.
The full hardware and proof test sequence above targets Linux.

Actions resolves one compiler for the whole boot matrix. When a new
wave is still being published, it checks the first-parent history of
Vesper main for the nearest tagged release at or above the recorded
wave. The job summary identifies both revisions. To reproduce this
policy run `python3 scripts/vesper_release.py --published`. An ambiguous
tag, missing checksum or failed download stops the build. The default
`sh scripts/build-vesper.sh` always requires an exact match at main.

For a historical rebuild, open [Boot images](https://github.com/robot-head/nocturne/actions/workflows/boot-images.yml),
choose **Run workflow** on `main` and enter a published tag such as
`wave-205` in **vesper_wave**. Leave it blank for the newest published
release. The rebuild selector accepts only a unique wave tag in the
latest 64 first-parent commits of Vesper main. To reproduce that
selection locally, run `python3 scripts/vesper_release.py --rebuild wave-205`.
Use the returned executable path as `VESPER`. The release resolver never
accepts a user-supplied compiler URL.

For development, `--source` fetches a checkout for package sources and Lean
models. The proof exporter uses the same published compiler as the images.
Only the optional `--from-source` mode downloads the bootstrap seed with
Git LFS and invokes Bazelisk as `bazel` on `//:vesper_shipped` (24 GiB
reservation). Either mode accepts `--locked`. An existing `VESPER` path
works too.

Native workers, import-free components such as [Atelier](atelier/)
checks and [Forge](nucleus/forge/) macros, and the source receipt
exporter all use `VESPER`. A leftover `VESPER_STAGE2` setting is
ignored. Worker cache keys include the compiler digest.

### Check and update the distribution

The generated [Loom root](Loom.toml) describes the release set. It has
no executable. Its permissions cover all linked packages. Each component
retains its own checked source manifest, including the [Nucleus](nucleus/Loom.toml)
with an empty ceiling. The [lock](Loom.lock) binds the BLAKE3 digest of
[Loom.sources](Loom.sources) in the distribution version. See the
[release checks](tools/loom.md) for the exact inventory and update process.

```sh
sh scripts/test-loom.sh
python3 scripts/loom.py --sbom build/nocturne.cdx.json
```

## Nucleus

`nucleus/` is a dependency-free Vesper package implementing the bounded software custody layer described in manuscript §§1.3, 2.1–2.3, 3.1–3.2, 5.1 and 6.1. Its `capability_ceiling = []` omits ambient allocation and external host effects.

- Provision a validated physical extent of 1–64 4 KiB frames, with a nonzero region identity and recognized read/write/execute rights.
- Select the lowest free frame using a bit scan, move its linear token out of the pool, attenuate rights without escalation, return tokens only to their original pool, and refuse pool retirement with outstanding frames.
- Delegate disjoint masks from a donated, 64-slot capability derivation tree. Bind each operation to its region, owner and nonwrapping generation. Revoke whole subtrees only when all their frames are back. The optional per-task selector index rotates donated cells under `@fip`.
- Decode closed syscall words, scale Q32 timer ticks with saturation, and keep nested interrupt guards pinned and linear.
- Index 16-leaf translation blocks by a bit-sliced Sv48 radix, a two-bank cuckoo table with overflow stash, or a sorted flat map. Compare architectural mappings exactly, independently of physical slot order.
- Move a frame into a mapping, quarantine both slot and address at unmap, and recover the original frame only after matching the root incarnation, mapping serial, slot, address, ASID and each affected hart exactly once.
- Keep a timed-out Type-2 or HDM window in a linear `RdmaReap` until the adapter supplies exact, ordered invalidation and drain evidence and every local hart has acknowledged the translation change. The borrowed counter measures outstanding work. Only the test host constructs an atomic.
- Escrow frames in a 16-entry DMA queue. A matching CQE or queue drain permits removal of the IOVA. An independent IOTLB fence releases the frame. A timed-out task receives no notification. The linear transfer holds its frame while a fission handler resumes or reaps the 24-byte notification cell.

Run the reproducible positive and negative controls from the repository root using a current Vesper compiler and Python 3 (for strict lint-report validation):

```sh
VESPER=/path/to/vesper sh scripts/test-nucleus.sh
```

The script checks package-wide typed lint, runs an external boot-map consumer, and exercises the donated tree and private custody operations in the evaluator, JIT and native executable. Test-only destructors and fault injection live under `tests/`. The negative controls require the expected diagnostic for lost, moved or duplicated authority, reversed IRQ restoration, and external access to private constructors.

The runtime checks in the Nucleus complement the erased proof-only lineage definitions. Boot must supply non-overlapping ranges and unique region identities. The trusted trap path must supply the current actor. The architecture adapter must remove mappings and authenticate hardware completions. The replay does not establish a hardware or machine-code proof.

### Lexical translation models

The [engines package](engines/src/lib.ves) implements `MmuEngine` for
`VSpace` with three named models, distinct cursor types and a linear
shootdown. Each delegates to the nucleus table algorithms. These software
cursors confer no frame authority. The RV64 board uses Sv48.

Run `sh scripts/test-engines.sh` to exercise model selection, cross-brand
rejection and delayed reuse. Vesper excludes the generated dispatch bodies
from ordinary lint. The script matches the exact 69 excluded source ranges
and repeats typed lint on those methods as ordinary functions with explicit
receivers. The [quotient contract](contracts/vspace.ves) runs in the source
evaluator and rejects an observer that leaks hidden rehash history. The
native receipt verifier currently supports a smaller Boolean fragment.
Mapping equality in the nucleus always compares the actual entries.

## Boot the kernel

### Run an Actions build

Open [Boot images](https://github.com/robot-head/nocturne/actions/workflows/boot-images.yml),
choose a successful run on `main` and download **nocturne-serial.zip**
or **nocturne-display.zip** under Artifacts. Sign in to GitHub to download.
Both archives contain RV64, AArch64 and x86-64 guests, a launcher for
each board, a sample Oxbow volume, SHA-256 checksums and a boot transcript.
The run summary gives the digest of each ZIP. Compare it before extraction.

~~~sh
# Ubuntu 24.04, with no Vesper installation
sudo apt install qemu-system-misc qemu-system-arm qemu-system-x86 unzip
sha256sum nocturne-serial.zip
unzip nocturne-serial.zip
cd nocturne
(cd riscv64 && sha256sum -c SHA256SUMS)
sh riscv64/boot.sh
~~~

Use `sh aarch64/boot.sh` or `sh x86_64/boot.sh` for the other boards.
Try `prism sysinfo`, `help` and `exit`. The serial ZIP also includes
`sh aarch64/boot-16k.sh` for [16 KiB translation on QEMU virt](nucleus/ports/#aarch64).
Look for `TG0=16KiB` before the prompt. This variant uses the same shell
and isolated worker with no device grants.

For [five-level x86-64 paging](nucleus/ports/#five-level-paging), run
`sh x86_64/boot-la57.sh` in the serial ZIP. Both the boot message and
`prism sysinfo` should report `PML5`. The default launcher uses `PML4`.

Run `sh aarch64/boot-m1n1.sh` from the serial ZIP to exercise the
firmware handoff. QEMU loads a stage-1 fixture and a separate raw
payload. Look for `m1n1 fixture` above the Vesh prompt. Add `--sprr`
to check client and worker permission changes against the active page
tables. The Apple register bank is simulated. These files are for QEMU
virt only.

For Apple bring-up, `bin/nocturne build aarch64 --m4` builds two
[experimental raw T8132 payloads](nucleus/apple/#raw-console-payload).
The separate [SPRR variant](nucleus/apple/#permission-remapping)
requires exclusive control of the permission registers. Both require an
authenticated m1n1 handoff. Physical M4 boot remains unverified.

For the graphical edition, extract
the display ZIP into a separate directory. Type in the QEMU window with
a US keyboard layout or in the terminal where you started QEMU. Try
`frame put "evening star"` and `vscan e |>> conduit --grid`.
Press **F12** in QEMU to [inspect the initial task's capabilities](nucleus/display/#f12-inspection).
Press it again to return. The serial console remains live during inspection.
In either edition, type `vscan e |> vrel --sum=@o` and press Tab to
complete `@offset`. Press Enter to run the query.
To try [Folio](services/vesh/console/#edit-a-frame-in-folio), enter
`folio`, type some text and press **Ctrl-O**. Use `frame show` to see
the result. **Ctrl-C** discards a draft. Both operations leave disks untouched.
To try [Lumen](services/vesh/console/#read-a-document-in-lumen), enter
`frame put "<h1>Evening</h1><p>Hello, Nocturne.</p>"`, then `lumen`.
The guest worker formats the document. Use `frame show` to read the source.
Set `NOCTURNE_HEADLESS=1` to suppress the display window.
The serial and display launchers attach neither a disk nor a network interface by default.

For a firmware boot on x86-64, choose **nocturne-uefi.zip** from the
same run. Extract it separately. The [UEFI launcher](nucleus/uefi/) starts
QEMU q35 with OVMF and a read-only boot disk. Wait for `vesh>`, then
try `prism sysinfo` and `exit`. Use this unsigned image in QEMU only.

~~~sh
sudo apt install qemu-system-x86 ovmf python3 unzip
sha256sum nocturne-uefi.zip
unzip nocturne-uefi.zip -d firmware
cd firmware/nocturne/x86_64
sha256sum -c SHA256SUMS
python3 boot.py
~~~

To try [NVMe storage](nucleus/uefi/#nvme-storage), start
`python3 boot.py --volume evening.oxbow`. Enter `oxbow get welcome`
and `exit`. To save changes, copy the sample and start
`python3 boot.py --volume copy.oxbow --write-volume` on your copy.
The boot disk stays read-only. The storage guests require
[scalable VT-d](nucleus/uefi/#vt-d-remapping) on q35. The launcher
configures this automatically in QEMU.

For x86-64 with PCID, INVPCID and hardware control-flow checks,
select **nocturne-bochs.zip**. On Debian 13 run the following commands.

~~~sh
sudo apt install python3 bochs bochs-term vgabios unzip
sha256sum nocturne-bochs.zip
unzip nocturne-bochs.zip -d bochs
cd bochs/nocturne
python3 -I x86_64/boot.py --la57
~~~

Run `prism sysinfo` and look for `CET SHSTK IBT`. Use `exit` to quit.
The default without `--la57` uses a Haswell model with four-level paging.
Both use the serial console, with no disk, display or network grants.
The launcher needs Python 3.11 or later and Bochs 3 on Linux.

The [workflow](.github/workflows/boot-images.yml) runs on pushes to
`main` and on manual dispatch. It builds and boots each image, verifies
the task ABI and checks the extracted launchers in their target emulators
before uploading. It also tests volume grants in QEMU.
The Actions summary and the ZIP's `nocturne/README.txt`
record the selected Vesper wave, full commit and compiler archive SHA-256.
GitHub retains the ZIPs for up to 30 days.

### Build from a checkout

Run the [guest shell](services/vesh/console/) with Python 3, Zig 0.14.1,
QEMU and the Vesper compiler above. The Prism card reads the running
guest's ISA, timer, selector and frame permissions. `prism vscan` searches
the note in a second, timer-preemptible Vesper task with a private
address space. `prism pulse-top` shows the dispatcher counters.

```sh
bin/nocturne run riscv64 --harts 2
bin/oxbow build/evening.raw new --blocks 64
printf 'evening star' | bin/oxbow build/evening.raw put greeting
printf 'oxbow load greeting\nprism vscan e\n' | bin/nocturne run riscv64 --volume build/evening.raw
printf 'frame put "evening star"\nprism vscan e\nframe unmap\nframe map\nframe show\n' | bin/nocturne run aarch64
printf 'prism sysinfo\n' | bin/nocturne run aarch64 --arm16
printf 'prism sysinfo\n' | bin/nocturne run x86_64 --la57
printf 'frame put "night sky"\noxbow save copy\n' | bin/nocturne run aarch64 --volume build/evening.raw --write-volume
printf 'oxbow get copy\n' | bin/nocturne run x86_64 --volume build/evening.raw
bin/oxbow build/evening.raw get copy
bin/nocturne build --archive build/nocturne-qemu.zip
bin/nocturne run x86_64 --uefi
bin/nocturne build x86_64 --uefi --archive build/nocturne-uefi.zip
bin/nocturne run x86_64 --uefi --volume build/evening.raw
sh build/console/x86_64/boot.sh
python3 build/console/riscv64/volume.py build/console/riscv64/evening.oxbow
```

With Bochs 3 and its term plugin installed, try
`bin/nocturne run x86_64 --bochs` or add `--la57` to exercise
[PCID and INVPCID](nucleus/ports/#tagged-address-spaces) on a serial
board. The latter also enables [CET shadow stacks and indirect branch
tracking](nucleus/ports/#user-shadow-stacks). Build both variants with
`bin/nocturne build x86_64 --bochs --archive build/nocturne-bochs.zip`.

Use the [guest display](vesperglass/terminal/) to see the boot splash,
login glyph and live Prism card on the board's framebuffer. Add
`--keyboard` to type in the QEMU window. The serial terminal remains
available. Capture works on a headless host.

```sh
bin/nocturne run riscv64 --display --keyboard
printf 'prism sysinfo\n' | bin/nocturne run aarch64 --capture build/guest.png
bin/nocturne build --display --keyboard --archive build/nocturne-display.zip
sh build/display/x86_64/boot.sh
```

To [fetch one page](services/vesh/console/#one-origin-per-guest) into the
guest frame, grant a single public HTTPS origin with `--net-origin` or a
loopback service with `--local-origin`. The broker accepts GET requests
for that origin only. The default guest has no NIC. With a local service
that returns a body of up to 4096 bytes, try the following pipeline.

```sh
printf 'prism net-cap\nprism fetch "http://127.0.0.1:8000/"\nvscan star |>> vrel --count\n' |
  bin/nocturne run riscv64 --local-origin http://127.0.0.1:8000
```

For a signed deployment, [package and boot a machine through
Astral](astral/#booting-a-signed-machine). Its system profile pins the
board, user programs, hart count, display, broker origin and volume access.

For Linux workloads, [Aegis](aegis/) imports local OCI layouts into
an Astral store and reads individual image pages. On all three QEMU
system emulators, `bin/aegis run` boots [a static Linux process](aegis/#static-linux-on-nocturne)
or [a musl PIE with its own loader](aegis/#dynamic-musl) on Nocturne for Tier 1. For Tier 2
give it a matching Linux kernel with `--kernel`. Direct QEMU can also
attach a signed [compute channel](aegis/#compute-channels-in-linux)
using scripted device queues and two host Vulkan kernels.

All three serial boards can mount the same Oxbow image one at a time.
The guest gets read-only access by default. Adding `--write-volume` grants write access to the whole image.
The [guest commands](services/vesh/console/) include journaled writes,
reflinks, moves and checkpoints.

`build` boots and tests each image before exporting it. Each directory
under `build/console` is portable to another host with the corresponding
QEMU system emulator. The separate acceptance images below exercise
fault paths and record architectural traces.

The [RV64 board](nucleus/rv64/README.md) boots a freestanding Sv48 kernel
and unprivileged acceptance task in QEMU. It exercises real traps, timer
interrupts, per-hart invalidation, PMP, capability-backed mappings and fault
upcalls. Separate VirtIO and PCIe NVMe tests check real DMA against a
disposable disk, including refusal of an unsupported NVMe sector size.
The board guide covers the ABI, tool dependencies and trust boundary.

```sh
sh scripts/test-rv64.sh
python3 scripts/rv64.py build --harts 2
```

The [Arm and x86 ports](nucleus/ports/README.md) share Vesper paging,
trap delivery and a linear domain guard. Four QEMU CPU models exercise
EL0 and CPL3, GICv3 and PIT timers, PKRU and fallback page isolation.

```sh
sh scripts/test-ports.sh
python3 scripts/ports.py build aarch64
python3 scripts/ports.py build x86_64
```

## Memory services

The [Strata services guide](services/README.md) covers mount lookup,
transactional copy-on-write splits, SIMD dirty-page scans, lazy reclamation
and bounded parallel page clearing. Run `sh scripts/test-services.sh` and
`sh scripts/test-pulse.sh`. Set `VESPER_SOURCE` to a matching Vesper
checkout to avoid fetching the standard library.

## Conduit, Vesh and Prism

The Linux host adapters require CPython 3.11+, the [Python dependencies](tools/requirements.txt), a host C linker, the
Vesper compiler and its matching source tree. The first invocation
builds the Vesper libraries in `build/native`. Set `VESPER_SOURCE` to
reuse an existing checkout at the revision in `tools/vesper.rev`.

```sh
sh scripts/vesper-source.sh
bin/conduit --boot
bin/vesh --login </dev/null
bin/prism sysinfo
bin/prism --help
printf 'one two one\n' | bin/vesh -c 'vscan one |>> vrel --count'
```

Use `bin/vesh --build examples/vesh/slow.vesh -o build/slow` for a
[standalone streaming service](services/vesh/stream/). Bind the same
source to the [isolated guest worker](services/vesh/console/#running-a-compiled-pipeline)
with `bin/nocturne run --service examples/vesh/slow.vesh` and invoke it
over the current frame with `prism service`. To bind the reduction to a
[signed machine](astral/#signed-frame-reductions), pass the same
`--service FILE` to `bin/astral machine --from-source` and to
`bin/nocturne run --store STORE`.

See the [Vesh scripting guide](services/vesh/) and [Prism commands](prism/)
for typed pipes, diagnostics, jobs and transaction examples. See also
the [live cards](brand/), [sealed data pages](services/conduit/),
[Chorus control lane](services/control/), [directory grants](services/wallet/)
and [Oxbow volume commands](services/oxbow/).

[Lumen](lumen/) provides the origin-bound network broker for `fetch` and
`net-cap`. Network access starts disabled. Run `sh scripts/test-lumen.sh` to
check the origin and capsule rules and exercise the loopback transports.

## VesperGlass, Folio and Lumen

[Run the desktop](vesperglass/) with a live Conduit session, the Folio
editor and [Lumen](lumen/). The hosted display uses Vello on Vulkan, SDL2, and explicit Oxbow
directory grants. Use the capture path for a headless smoke test.

~~~sh
sh scripts/build-vello.sh
bin/vesperglass --capture desktop.png
bin/vesperglass --url lumen:home --capture browser.png
~~~

## Rebuild the manuscript

Install [Typst 0.15.1](https://github.com/typst/typst/releases/tag/v0.15.1) and run from the repository root:

```sh
typst compile --ignore-system-fonts nocturne-vesper-os-manuscript.typ nocturne.pdf
```

The document is self-contained, including the [Nocturne mark](brand/README.md)
and the Conduit card. With Poppler and Python 3 installed, run
`python3 scripts/manuscript.py` to verify the code listings, bibliography,
PDF, emblem and chapter links. Add `--write` to regenerate the PDF, cover,
SVG and reader navigation. GitHub Pages serves the root of `main`.

## Source preservation

The SHA-256 digests of the two raw uploads are

- Original `e4e3bbbd721504a223a7a1882a8ffd6de7a6697d95318c92cd0e42c18e496a96`
- Revision `a595948b9c8db6bbc74a51432922b2415452a942dbdf7b05c0f6cb2eb86509f2`

The buildable revision decodes HTML entities, repairs Typst syntax and
math notation, fits the abstract and tables, and incorporates the supplied
emblem design and ASCII splash. The manuscript's code examples remain
as supplied. Its technical claims and references are author-provided.

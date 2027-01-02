# Astral

Run `sh scripts/test-astral.sh` from the repository root.

## ELF admission

[plan](src/lib.ves) checks the capsule subset of little-endian ELF64.
The loader must copy each checked file range into fresh zero-filled pages,
use the virtual addresses in the resulting plan and ignore physical
addresses and section headers. Only executable files with a single RX
extent and up to two following R or RW extents are accepted. The program
headers are contiguous, page-aligned loads. Each extent is at most 64 MiB.
No interpreter or automatic fixups are allowed in this profile.

[acceptable](src/image.ves) applies to the final executable bytes, including
any earlier relocations. The flag `shared` adds a landing-instruction
requirement. It does not attest to branch-target integrity. Enabling a
shared domain also requires enforced control flow, no aliases or adjacent
executable pages from other sources, immutable code and trusted trap paths.
Use a separate address space if those conditions cannot be established.

Arm considers each aligned instruction and uses the encoding of
`msr POR_EL0, Xt` from the architecture, as well as the document's two
reserved encodings. The §4.5 scan also excludes the Apple
`S3_6_C15_*` write range from every Arm capsule so an admitted image
can move between Arm boards. This applies to separate address spaces
as well as shared domains. x86 checks the entire byte stream, including unaligned
positions, and conservatively rejects extended-state restore groups.
RISC-V relies on machine-mode PMP and checks halfword alignment.

## Signed generations

The host adapter uses the same Vesper Castore, Oxbow and profile routines as
the executable tests. It needs the Vesper source checkout, a native compiler,
Lean 4.37.1 and the host dependencies documented in the repository. Run the
commands below from the root of a built checkout in a fresh working directory
or change `demo` to an unused path.

```sh
mkdir -m 700 demo demo/keys demo/source
bin/prism --vault demo/keys vault --action=create --key=builder
bin/prism --vault demo/keys vault --action=public --key=builder > demo/builder.npb
bin/astral init demo/store --publisher demo/builder.npb
cat > demo/source/Loom.toml <<'MANIFEST'
[package]
name = "@os/welcome"
version = "0.1.0"
edition = "2026"
capability_ceiling = []

[astral]
kind = "data"
MANIFEST
echo 'format = 1' > demo/source/Loom.lock
echo 'welcome' > demo/source/motd
bin/astral pack --source demo/source --vault demo/keys --key builder > demo/welcome.vpkg
bin/prism --store demo/store astral import < demo/welcome.vpkg
bin/prism --store demo/store try preview 1
bin/vesh --store demo/store -c 'astral [@store=astral] switch 1'
bin/prism --store demo/store astral verify
```

The host vault holds unencrypted private seeds. Keep the owner-only key
directory outside all package source trees. The store gets public bundles
only. Use `--allow NAME` at provisioning to grant each required ceiling bit.
The default policy is empty. Supplying an archive on stdin to `pack` avoids
granting the packer a source directory. No package hook or script runs on
import or activation.

`astral list`, `status`, `inspect`, `closure` and `verify` return JSON.
Select by positive catalogue number or full lowercase BLAKE3 root. Staging
stores compressed 4 KiB records in immutable Oxbow shards, pins the signed
index and publishes the catalogue pointer last. A repeated realisation with
a different provenance stamp reuses the same row. A process interruption can
leave unreferenced extents. The next import can reuse those records. The
ledger holds at most 4,096 distinct roots. The active and previous pointers
for a profile change together in one Oxbow transaction. After switching to a
second generation, use `bin/prism --store demo/store astral rollback` to return
to the previous one. This selects a profile in the specified ledger. It
does not change the host bootloader.

### Dependencies

Each parent lists the requested version and explicit grant in its manifest
and the exact version and root in the lock. Every edge must attenuate
authority. For example, an optional input can be pruned by omitting it from
`[astral].features`. Only an empty-capability stub for the named interface
then remains. Include a lock entry exactly when the dependency is enabled.

```toml
# Loom.toml
[dependencies."@os/codec"]
version = "^0.1"
grant = ["Isa"]
optional = true
interface = "Codec"
```

```toml
# Loom.lock, with the installed root substituted
[dependencies."@os/codec"]
version = "0.1.2"
root = "<64 lowercase hex digits>"
```

The resolver refuses shadowed names, cycles, unreachable rows and stale
pins. [The Lean checker](../proofs/Astral.lean) and [its Vesper
counterpart](calculus/src/lib.ves) must both accept the same ordered graph.
The correspondence between the host's extracted graph and the source
metadata remains part of the trusted adapter.

## Coprocessor firmware

Use the vault and publisher from [signed generations](#signed-generations).
Firmware packages are inert `data` trees with an empty capability ceiling,
no dependencies and no executable files. Each package's `Loom.lock`
pins the Castore root of the `firmware/` directory and the BLAKE3 digest
of every file. Pass the full package root from a trusted deployment
record to `firmware-check`. Generation aliases cannot select firmware.
These commands exercise the [driver checks](../drivers/firmware/) on
the host. They neither flash a device nor establish an IOMMU mapping.

For AD102, put locally obtained `gsp_ga10x.bin`, `fwsec-frts` and
`bootloader` in `demo/ada`. Signing attests to the supplied bytes.
Use firmware of known origin with the appropriate vendor authorization.
This check does not validate NVIDIA's internal firmware signatures.

~~~sh
bin/astral init demo/x86 --arch x86_64 --publisher demo/builder.npb
bin/astral firmware --target ad102 --source demo/ada --vault demo/keys \
  --key builder > demo/ada.vpkg
bin/prism --store demo/x86 astral import < demo/ada.vpkg
bin/astral firmware-check --target ad102 --store demo/x86 --root "$root" \
  --window 5 9 1 0x100000 0xC000000 --radix3
~~~

The example supplies domain 5, PASID 9, epoch 1 and a 192 MiB test
aperture at 1 MiB. The Astral pager faults in the three files. The digest
service measures the exact immutable bytes presented to the driver.
The driver checks the pin and aperture before copying each file and
clears the tail of its last 4 KiB page. The caller receives the complete
set only after all three checks pass. With `--radix3`, the
[AD102 driver](../drivers/#ad102-compute-channel) also constructs
three-level tables for the GSP firmware and reports their root IOVA,
page count and BLAKE3 digest. Reserve space at the end of the aperture
for two index pages plus one leaf per 512 GSP pages. Omit this option
to check just the staged files.

For t8132 use `--arch aarch64` in a separate store. Collect an authorized
snapshot in `demo/apple` with `ans.bin`, `agx.bin`, `dcp.bin` and a
`handoff.toml` giving each DART stream and physical base. For example,
this layout describes three non-overlapping test regions of 16 KiB each.

~~~toml
chip = 0x8132
ans = { stream = 0, base = 0x10000 }
agx = { stream = 1, base = 0x20000 }
dcp = { stream = 2, base = 0x30000 }
~~~

~~~sh
bin/astral init demo/arm --arch aarch64 --publisher demo/builder.npb
bin/astral firmware --target t8132 --source demo/apple --vault demo/keys \
  --key builder > demo/apple.vpkg
bin/prism --store demo/arm astral import < demo/apple.vpkg
bin/astral firmware-check --target t8132 --store demo/arm --root "$root" \
  --source demo/independent-boot
~~~

Only the three 64-byte NFW1 descriptors enter the package. The second
snapshot must come from an independent handoff in the same format.
The driver checks each device role, stream, address, extent and digest
against the observations. It never reads physical memory at addresses
supplied by a package. Both targets enforce a 64 MiB limit per region.
Run `python3 scripts/test_astral_firmware.py` to exercise both paths
with synthetic data and disposable keys.

## Demand paging

[Pager](../scripts/astral_pager.py) pins one file from an authenticated
index. `begin(i)` starts a background collective for the first page and its
signed startup hints. `fault(i)` joins the outstanding operation and publishes
a read-only leaf only after data delivery and verification. A one-unit policy
budget uses single-page demand reads. One collective can span multiple
physical runs. Each contiguous run takes one positional read, then passes
through the bounded [software copier](collective/src/lib.ves) in batches of
up to eight pages. The host runs a fresh Vesper worker per batch with two
streams and no path arguments. Queue completion and both IOTLB fences are
required before returning a destination to the fault handler.

The [Vesper materializer](fault/src/lib.ves) uses a 4 KiB region for a raw
or LZ4 block. The separate upstream BLAKE3 context uses allocation. A frame
is filled only after checking the uncompressed domain-separated leaf and all
relative relocations. This profile accepts sorted ELF64 RELA entries with a
zero symbol index, an aligned in-page target and a nonnegative addend inside
the same image. The final short page is zero-padded. No writable executable
mapping is allowed. A successful software translation does not grant access
to physical machine frames. Closing the address space joins the worker and
drops all stored records and mappings.

### Booting a signed machine

A bootable machine is a closed `kernel` package. Its signed Castore tree
contains the board, both user ELFs, a flat Multiboot image on x86-64,
the native ABI descriptions, a fixed machine record, and the local
permission and placement model with its rewrite receipt. Its `Loom.lock`
pins every executable and the kernel text digest. Import stores the
signed package as data. Switching the system profile requires a fresh
trusted rebuild and proof replay.

First prepare the Logos tools as described under
[proof-carrying grafts](#proof-carrying-grafts). Use a private host key
directory. The following example builds a one-hart writable RV64 system
and boots a copy of the example disk.

```sh
bin/nocturne build riscv64
mkdir -m 700 boot-demo boot-demo/keys
bin/prism --vault boot-demo/keys vault --action=create --key=builder
bin/prism --vault boot-demo/keys vault --action=public --key=builder > boot-demo/builder.npb
bin/astral init boot-demo/store --publisher boot-demo/builder.npb --allow-boot write
bin/astral machine --images build/console/riscv64 --access write \
  --vault boot-demo/keys --key builder > boot-demo/serial.vpkg
bin/prism --store boot-demo/store astral import < boot-demo/serial.vpkg
bin/prism --store boot-demo/store astral switch 1
cp build/console/riscv64/evening.oxbow boot-demo/notes.oxbow
bin/nocturne run riscv64 --store boot-demo/store \
  --volume boot-demo/notes.oxbow --write-volume
```

At the prompt, try `oxbow load greeting`, `prism vscan e` and
`oxbow save copy`. After exiting, `bin/oxbow boot-demo/notes.oxbow get copy`
reads the saved file. No path from the signed archive selects a host
volume. The store and disk are distinct resources.

* `--allow-boot` at provisioning sets the maximum grant for both the
  store and its configured publishers. Omit it to withhold machine
  privileges. `--access` at signing chooses `diskless` (default), `read`
  or `write`. The invocation must match that choice exactly. A read-only
  generation cannot be promoted with `--write-volume`.
* Add `--display` to `bin/nocturne build` and `bin/astral machine` for
  a graphical profile. Use `build/display/riscv64` as the image directory
  and include `--allow-display` alongside `--allow-boot` when creating
  the store. Then pass `--display` or `--capture FILE.png` to
  `bin/nocturne run`. A display profile must receive a display even
  with no host window. A serial profile cannot acquire a framebuffer
  at launch. Disk grants remain independent.
* To use the QEMU window for input, include `--allow-keyboard` alongside
  `--allow-display` at store creation. Use `--display --keyboard` to build,
  sign and run the machine. This applies to the display ZIP from Actions.
  A keyboard requires the `Input` bit in both ceilings. Adding or omitting
  the device at launch invalidates the selection. For `--capture`, choose
  a display profile with serial input only.
* The default profile has no network device. For a single origin, set
  `--allow-broker` alongside `--allow-boot`. The signer then uses
  `--from-source` in place of `--images`. Include the same `--net-origin`
  or `--local-origin` option at signing and launch. No connection to the
  named origin occurs during signing or activation.
* For RV64 with multiple harts pass the same `--harts N` to the build,
  the machine signer and the run command. For AArch64 or x86-64, use
  the target name on `bin/nocturne`, supply `--arch aarch64` or
  `--arch x86_64` at provisioning and signing, and choose the matching
  images directory. Both boards use one hart and support all three
  access levels. For a read-only system, set `--allow-boot read`,
  sign with `--access read` and omit `--write-volume` at boot.
* When signing an export, the signer reads only fixed regular file names in the selected
  directory. It checks the [boot layout](machine/) before signing.
  A publisher could still supply an inconsistent grant description.
  At switch time the local compiler rebuilds the board with the exact
  signed hart count, service, volume, broker and display grants. The checker compares all bytes
  and ABIs, including code outside the kernel text range. No script,
  linker argument or proof policy is loaded from a package.
* The [admission gate](../scripts/astral_machine.py) replays the
  authority projection with Sundance, the rewrite chain and the
  [machine and dependency proofs](../proofs/README.md) with Lean and
  Logos. The profile pointer changes only after these checks. Boot in
  a new process repeats admission and pins the selected epoch and
  authenticated bytes for the session. A mismatch fails the boot.
  Switch and launch can each take several minutes.

For example, after creating the keys above, this separate two-hart
profile grants a display and one loopback origin. It grants no disk.
The local service, if running, needs to return at most one page per GET.

```sh
bin/astral init boot-demo/local --publisher boot-demo/builder.npb \
  --allow-boot diskless --allow-display --allow-broker
bin/astral machine --from-source --display --harts 2 --local-origin http://127.0.0.1:8000 \
  --vault boot-demo/keys --key builder > boot-demo/local.vpkg
bin/prism --store boot-demo/local astral import < boot-demo/local.vpkg
bin/prism --store boot-demo/local astral switch 1
bin/nocturne run riscv64 --store boot-demo/local --display --harts 2 \
  --local-origin http://127.0.0.1:8000
```

Use `prism net-cap` to inspect the grant. See [guest networking](../services/vesh/console/#one-origin-per-guest)
for the fetch and storage commands. The signed origin is visible to
everyone with the package. The owner and publisher ceilings grant use of
the broker. The signer selects the origin, and the launching user must
supply that same origin. Changing it requires another signed generation.

This profile trusts the local checkout, compiler, proof tools and QEMU.
It establishes reproduction and model-level obligations. It provides
neither hardware secure boot nor refinement of the entire instruction
stream. Store a separate deployment for each trusted toolchain. Rebuild
a generation to move it to another toolchain.

Run `NOCTURNE_MACHINE_REPLAY=1 sh scripts/test-console.sh` for the
end-to-end test, including independent publisher and owner denials and a
failed rollback. The full local suite enables that replay.

### Signed UEFI boot

The x86-64 serial profile can also pin the actual PE32+ EFI application,
the firmware ABI and the board image inside one signed generation. The
signer and admission checker build them from the local checkout. A
Multiboot profile and a UEFI profile have different signed recipes.
Changing the boot method requires a new generation. The following
example uses the publisher created above and a disposable Oxbow image.

~~~sh
bin/astral init boot-demo/efi --arch x86_64 --publisher boot-demo/builder.npb --allow-boot write
bin/astral machine --from-source --arch x86_64 --uefi --access write \
  --vault boot-demo/keys --key builder > boot-demo/uefi.vpkg
bin/prism --store boot-demo/efi astral import < boot-demo/uefi.vpkg
bin/prism --store boot-demo/efi astral switch 1
bin/oxbow boot-demo/data.oxbow new --blocks 64
bin/nocturne run x86_64 --uefi --store boot-demo/efi \
  --volume boot-demo/data.oxbow --write-volume
~~~

The launcher rechecks both authenticated byte strings, assembles a
private EFI partition and runs [OVMF](../nucleus/uefi/). Only the data
image is writable. Omit the volume and use `diskless` for a machine
without a storage grant. The profile also supports a signed worker
service. Run `python3 scripts/test_astral_uefi.py` to check the signed
boot, grant denials and NVMe persistence end to end.

### A/B trials in QEMU

Use the active generation above as the recovery slot. The following
commands sign a second generation with a different worker and ask QEMU
to run the [one-shot firmware trial](../nucleus/uefi/#one-shot-boot).

~~~sh
bin/astral machine --from-source --arch x86_64 --uefi --access write \
  --service examples/vesh/slow.vesh --vault boot-demo/keys --key builder > boot-demo/trial.vpkg
bin/prism --store boot-demo/efi astral import < boot-demo/trial.vpkg
bin/astral switch 2 --store boot-demo/efi --uefi \
  --volume boot-demo/data.oxbow --write-volume
bin/nocturne run x86_64 --uefi --store boot-demo/efi --service examples/vesh/slow.vesh \
  --volume boot-demo/data.oxbow --write-volume
~~~

Use the generation number or full root printed by the import. The host
operator opens the owner-only store. Both boot options must pass fresh
reproduction and proof checks in this checkout and must request exactly
the given NVMe access. For two diskless machines omit both volume flags.
User code never receives the store. The trial sends `prism sysinfo` and
`exit` and requires the expected generation, user response and clean
supervisor exit before publishing the profile to Oxbow. A successful
switch includes `uefi.boot_next` and `uefi.fallback_root` in its receipt.
To trial a rollback, select the previous generation with the same command.

If OVMF falls back to the previous generation, the command reports
recovery and returns status 3. If either image fails admission or the VM
cannot finish its checks, the command returns status 2. The previous
selection survives both cases. The profile transaction does not cover
changes to a separately granted data disk. Use a disposable volume.

### Signed frame reductions

This diskless profile uses the builder identity created above. It
binds the [telemetry service](../examples/vesh/slow.vesh) to an isolated
worker without granting a disk, a display or a network device.

```sh
bin/astral init boot-demo/stats --publisher boot-demo/builder.npb --allow-boot diskless
bin/astral machine --from-source --service examples/vesh/slow.vesh \
  --vault boot-demo/keys --key builder > boot-demo/stats.vpkg
bin/prism --store boot-demo/stats astral import < boot-demo/stats.vpkg
bin/prism --store boot-demo/stats astral switch 1
bin/nocturne run riscv64 --store boot-demo/stats --service examples/vesh/slow.vesh
```

At the prompt, enter `frame put "0,3,50,200,9,0\n0,4,49,200,8,1"` and
then `prism service`. Only the first row meets the threshold, giving
`{"count":1,"sum":50}`.

The package carries a [closed description](machine/#numeric-worker-descriptions)
of the scan, comparisons and totals. Literal search strings are visible
to anyone with the package. At launch the local file asserts the expected
descriptor. Omitting it requests the standard worker. Either a mismatch
or a failed proof prevents launch. A new service requires a new signed
generation. The report gives the service digest and the separate model
replay for the decoded rows. The model excludes parsing and code generation.

## Proof-carrying grafts

The [local admission gate](../scripts/astral_pcc.py) accepts the closed
baseline and ranked policy recipes. It checks the publisher and deployment
ceilings, architecture, exact file set, modes, signed inputs, projection
receipt, instruction image and a fresh rebuild. The generation switch waits
for the dependency calculus, policy witnesses and external model check.
The guest path below admits closed integer modules. The gate also
accepts the machine recipe above. Other native executables
remain ineligible for activation.

Set up the checker from the same Vesper checkout as the compiler. Follow
the setup section of [Vesper's Logos guide](https://github.com/robot-head/vesper/blob/main/tools/logos42/README.md)
using Lean 4.37.1, Rust 1.101 and a new directory. Supply that directory
in the environment. The test runs real external rechecking and can take
an hour on a development machine.

```sh
export VESPER_LOGOS42_ROOT=/absolute/path/to/prepared/logos
export VESPER_LEAN=$(command -v lean)
export VESPER_LOGOS42=$(python3 scripts/build-logos.py)
sh scripts/test-certified.sh
```

The build uses the upstream oracle's public configuration with its extended
wall-clock budgets. The external checker covers all eligible declarations
in Vesper's rewrite witness, arithmetic oracle and ResourceModel42 snapshot.
Lean and Logos also recheck the local dependency calculus. The
policy model has a separate Lean kernel audit. A successful check does not establish a machine-code refinement
proof for the whole OS.

The ledger retains the selected root. The authority to map that policy RX
is local to a checked session and is lost on restart. A failed check, a
cancelled installation or a preview leaves the current selection intact.
Reopening a selected slot requires fresh replay before use. The pager
compares each faulted page with the freshly checked image.

### Live tenant policy

The grant for a graft installation is independent of general store
administration. After preparing the Logos tools and a signing key as
above, choose an unused store directory and an explicit publisher.

```sh
bin/astral init demo/grafts --publisher demo/builder.npb --allow FaultPolicy
bin/astral policy --slot FaultPolicy --preference ranked --arch rv64 \
  --vault demo/keys --key builder > demo/fault.vpkg
bin/prism --grafts demo/grafts graft --slot=FaultPolicy < demo/fault.vpkg
```

The last command returns the proof inventory and the new generation.
In a persistent Vesh session, pass the same `--grafts` grant and submit
a package from the granted input lane. The `prism sysinfo` card names
only the grafts whose proofs are live in that session. The four dispatch
slots take a tenant-specific offer and a separate checked lease. A
stale epoch or spent fuel selects a bounded fallback.

A tenant passed to `Pager` can select demand reads or signed startup hints,
then choose between FIFO and distance-based eviction of unconsumed
prefetch records. The page being faulted and all published translations
are excluded from eviction. Polymorph learns from cache hits and the
maximum fault latency during a mapping. A busy controller declines a second
trial. Vesh offers its scheduler a serial or speculative pair only after
the directory independence test has succeeded.

## Signed Wasm guests

The [guest packer](../scripts/astral_wasm.py) accepts the closed
[integer profile](../lumen/README.md), up to 256 KiB per module. It locks
the module digest and signs the launch parameters along with the code.
The defaults select an argument-free export named `main`. Neither native
code nor a publisher's success report can replace the local build.

After preparing the checker and vault above, use an empty system store.
This example needs the RV64 Linux user emulator on a non-RV64 host.

```sh
bin/astral init demo/guests --publisher demo/builder.npb --arch rv64
python3 -c 'import wasmtime as w,sys;sys.stdout.buffer.write(w.wat2wasm(open("examples/lumen/count.wat").read()))' >demo/count.wasm
bin/astral wasm --vault demo/keys --key builder --name @local/count \
  --arg 7 <demo/count.wasm >demo/count.vpkg
bin/prism --store demo/guests astral import <demo/count.vpkg
bin/prism --store demo/guests astral switch 1
bin/astral run demo/guests
```

The result includes the value 42, remaining fuel and a binding to the
rebuilt image. Reopening the store repeats admission before the pager
compares the signed module with the checked input. A missing checker,
a nonempty ceiling or a changed digest stops admission. The generation
switch commits only after all members of the closure pass.

## Crucible workspaces

For OCI image layouts see [Aegis](../aegis/). `astral oci-import` also
uses a signed read-only sysroot. Linux modes live in the guest metadata.

A workspace carries its normal Vesper 2026 Loom.toml and a Crucible v1
Loom.lock. The lock pins the manifest bytes, all five Castore roots,
publisher identities and exact package names and versions. A signed
sysroot has an empty ceiling, no dependencies and no writable or
executable files. Both direct and transitive system activation are denied.
Each tool directory is self-contained. Place the tool at bin/vesper,
bin/lean, bin/logos42 or bin/prism inside its respective tree. For headers,
pass an explicit .vsys path. Each input tree has a 512 MiB capture budget
and reserves its top-level Loom.toml and Loom.lock for the signed metadata.

For each of the five roles, package and import the tree, then keep the
full printed root. This example assumes the store and publisher above.

~~~sh
bin/crucible pack vesper tools/vesper --vault demo/keys --key builder \
  --name @tools/vesper --startup 0 > demo/vesper.vpkg
bin/crucible pack headers tools/sdk --vault demo/keys --key builder \
  --name @tools/sdk --entry include/board.vsys > demo/sdk.vpkg
bin/prism --store demo/store astral import < demo/vesper.vpkg
bin/prism --store demo/store astral import < demo/sdk.vpkg
~~~

With all five packages installed, write the lock for a new workspace.
Inspect or read a range without extracting an archive.

~~~sh
bin/crucible lock project --store demo/store --vesper "$compiler" \
  --lean "$lean" --logos42 "$logos" --headers "$sdk" --prism "$prism" \
  > project/Loom.lock
bin/crucible inspect project --store demo/store
bin/crucible read project headers/include/board.vsys --length 256 --store demo/store
~~~

The in-process Catalog keeps checked indexes within one open store. Each
Environment has fresh private mappings. Reopening an unchanged metadata
pair reuses its prior signature and pin checks. A changed pair is checked
again. Pages are verified and faulted through the Vesper pager and Copier.
The timings in inspect start after opening the store and exclude first
use of each tool. They are measurements for that run, without a latency
guarantee.

On Linux with libfuse3, mfusepy 3.2.0 and unprivileged mounting enabled,
create a private empty directory and run the foreground adapter.

~~~sh
mkdir -m 700 sdk-view
bin/crucible mount project sdk-view --store demo/store
# In another terminal, after use
fusermount3 -u sdk-view
~~~

Mounts are read-only, nodev, nosuid and noexec. This exposes pinned
development inputs. The host adapter never executes a workspace-selected
native binary. An isolated tool runner must supply its own admission policy
and runtime. Run python3 scripts/test_crucible.py for the paging, lock,
signing, denial and optional Linux callback tests.

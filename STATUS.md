# What runs in Nocturne

**Bootable in QEMU** — RV64, AArch64 and x86-64 run the Nucleus, an
unprivileged Vesh console and a worker shared by Prism and the Lumen reader.
Each board can edit a UTF-8 frame in Folio, read a small HTML document,
display the terminal, attach an Oxbow volume and use a broker restricted
to a single origin. RV64 also supports multiple harts. The serial ZIP
includes an extra [16 KiB Arm guest](nucleus/ports/#aarch64) and an
[x86-64 guest with five-level paging](nucleus/ports/#five-level-paging).
A separate
[x86-64 UEFI disk](nucleus/uefi/) boots the serial console via OVMF.
The [Bochs 3 ZIP](nucleus/ports/#tagged-address-spaces) runs x86-64
with PCID and INVPCID, plus PKRU and CET on the Sapphire Rapids model.
The [experimental T8132 build](nucleus/apple/#raw-console-payload)
links raw m1n1 payloads with and without permission remapping.
Relocation, Vesh and the worker run with QEMU test devices. The serial
bundle includes a simulated [SPRR register bank](nucleus/apple/#permission-remapping).
The Apple hardware path still needs silicon testing.

**Hosted on Linux** — The larger Vesh and Prism toolsets, Astral deployment
tools, VesperGlass desktop, Lumen, Atelier, Folio and pod processes use
host services. Running these tools on a Linux workstation exercises more
features than booting the current images.

## Try the system

Follow the [setup and boot guide](README.md#boot-the-kernel). To build a
single board locally, export `VESPER` and run `bin/nocturne run riscv64`.
At the guest prompt, try the following commands.

~~~text
prism sysinfo
frame put "evening star"
prism vscan e
frame unmap
prism vscan e
frame map
prism pulse-top
exit
~~~

The first scan should report offsets 0 and 2. After unmapping, the
second scan should report that the frame is unavailable. Reaching
`Nucleus  donation retired` checks that the session returned its resources.

For the graphical edition, use `--display --keyboard`. The QEMU window
and the launching terminal share one line editor. After mapping the
frame again, try `vscan e |>> conduit --grid` or `vscan e |>> conduit --plot`.
Both editions support Tab completion. With the same text in the frame,
`vscan e |>> vrel --count --sum=offset` returns `{"count":2,"sum":2}`.
Run `folio` to edit that frame. Press Ctrl-O to apply, then `frame show`
to read the result. Ctrl-C cancels the edit.

## Coverage by chapter

The linked checks are reproduction entry points. A passing model,
interpreter or emulator test establishes the behavior it exercises.
Several chapters also make timing or hardware claims that require
separate measurements.

| Chapter | Implemented path | Scope and remaining work | Local checks |
| --- | --- | --- | --- |
| 1 · Architecture | [Boot and dispatch](nucleus/dispatcher/) between two isolated tasks with explicit resource donations | Bounded boot configuration. The manuscript's comparative performance numbers require separate experiments | [Console](scripts/test-console.sh) |
| 2 · Ownership | [Frame custody](nucleus/), four modal axes, delegation, revocation, generation checks and linear transfer | Boot must provide disjoint ranges. The lineage proof covers the modeled history and operations | [Nucleus](scripts/test-nucleus.sh), [lineage](scripts/test_lineage.py) |
| 3 · Translation and regions | Three translation indices, exact canonical exports and shootdown quarantine. [Strata](services/) manages scoped allocation, copy-on-write, tiled metadata and reclamation | Software translation blocks have 16 leaves. Region services and page clearing also use hosted adapters | [Models](scripts/test-engines.sh), [services](scripts/test-services.sh), [Pulse](scripts/test-pulse.sh) |
| 4 · Architecture ports | [RV64](nucleus/rv64/) Sv48, [Arm and x86](nucleus/ports/) user isolation, traps, timers, fault upcalls, vector state, [PCID and INVPCID](nucleus/ports/#tagged-address-spaces) and [CET shadow stacks](nucleus/ports/#user-shadow-stacks) | QEMU and Bochs exercise available features and fallbacks. Physical hardware, FRED and Arm permission overlays need hardware evidence | [RV64](scripts/test-rv64.sh), [ports](scripts/test-ports.sh) |
| 5 · Execution and policy | Syscall dispatch, [graded policies](grafts/), budgets, realtime checks, policy feedback and XDP programs | Source cost bounds do not establish interrupt latency or real-time deadlines | [Grafts](scripts/test-grafts.sh), [tuner](scripts/test-tuner.sh), [XDP](scripts/test-xdp.sh) |
| 6 · I/O and storage | DMA escrow and reaping, [driver envelopes](drivers/), VirtIO, RV64 NVMe tests, [Oxbow](services/oxbow/) recovery and shared disk format | QEMU devices and explicit drain evidence. Physical IOMMU and device fault containment remain unvalidated | [Drivers](scripts/test-drivers.sh), [copying](scripts/test-copier.sh), [Oxbow](scripts/test-oxbow.sh) |
| 7 · Vesh and Conduit | [Shell](services/vesh/), jobs, wallets, speculative edits, [redacted history sync](services/vesh/#synchronizing-history), [typed pages](services/conduit/) and remote reduction checkpoints | The [guest console](services/vesh/console/) supports a smaller language and one compiled worker. The hosted data channel uses Linux facilities. History peers need an authenticated transport | [Vesh](scripts/test-vesh.sh), [Conduit](scripts/test-conduit.sh), [wallets](scripts/test-wallet.sh), [sync](scripts/test_history_sync.py) |
| 8 · Prism | [24 command schemas](prism/), typed arguments, stream operations, scanning, aggregation, stable sorting, [guest top and tail queries](services/vesh/console/) and [guest wire conversion and patching](services/vesh/console/#inspect-and-patch-bytes) | The hosted dispatcher and file adapters rely on Linux. Only a subset of commands runs on the boot images | [Prism](scripts/test-prism.sh), [pipelines](scripts/test-pipeline.sh) |
| 9 · Astral | [Package admission](astral/), signed generations, policy and Wasm gates, rebuild checks, activation and rollback | Signing, admission and launch run on the host. Local key storage requires a protected directory. Use disposable test keys | [Astral](scripts/test-astral.sh), [machine](scripts/test_astral_machine.py) |
| 10 · VesperGlass | [Hosted desktop](vesperglass/), Vello rendering, [guest terminal](vesperglass/terminal/) and [F12 capability inspection](nucleus/display/#f12-inspection) | QEMU switches between a client surface and a supervisor snapshot. Physical trusted input, credential handling, VBlank and sustained 120 Hz need validation | [Glass](scripts/test-glass.sh), [terminal](scripts/test_ramfb_terminal.py) |
| 11 · Lumen | [Origin isolation](lumen/), broker, layout, Wasm admission, media, HTML parsing, a restricted script host and a [guest reader](services/vesh/console/#read-a-document-in-lumen) | QEMU supports 4 KiB documents, one origin per boot and no active content. The hosted browser covers a subset of the web platform | [Lumen](scripts/test-lumen.sh), [media](scripts/test-codecs.sh), [legacy HTML](scripts/test-servo.sh) |
| 12 · Atelier and Folio | [Atelier](atelier/), shared sequences, diagnostics, typed holes, proof views, extension checks, recorded replay and [guest Folio](services/vesh/console/#edit-a-frame-in-folio) | The guest edits one 4 KiB UTF-8 page on serial or the graphical terminal. The full development environment runs on the host. Workspace mounting needs FUSE | [Atelier](scripts/test-atelier.sh), [Folio](scripts/test-folio.sh), [workspace](scripts/test-workspace.sh) |
| 13 · Pods | [Capsule handoff](pod/), state transfer, software nodes, checkpoints, failover, RV64 task migration and reconciliation | Software transport and bounded tasks. Physical CXL coherence and RDMA ordering need device tests | [Pod](scripts/test-pod.sh), [CLI](scripts/test-pod-cli.sh) |
| 14 · Verification | [Lean and Logos](proofs/), Sundance source receipts, code generation checks, Loom inventory and ABI gates | Evidence covers the listed theorem roots, expressions and target paths. The entire kernel and all three binaries do not yet have end-to-end proofs | [Proofs](scripts/test-certified.sh), [code generation](scripts/test-codegen.sh), [Loom](scripts/test-loom.sh) |
| 15 · References | [Buildable monograph](nocturne-vesper-os-manuscript.typ), [PDF](nocturne.pdf), mark, cards and bibliography | Document checks cover rendering and internal references. Performance claims require their own evidence | [Manuscript](scripts/manuscript.py) |

## Bare-metal and development additions

The [expanded manuscript](nocturne.pdf) adds seven sections. These
distinctions matter when choosing hardware or downloading an image.

| Section | Available now | Remaining work |
| --- | --- | --- |
| 4.5 · Firmware bootstrap | [x86-64 UEFI entry in QEMU](nucleus/uefi/), [memory extents](nucleus/firmware/), ACPI discovery, [scalable VT-d, multi-unit routing and interrupt remapping](nucleus/uefi/#vt-d-remapping), [scripted AD102 ReBAR](nucleus/pcie/), [m1n1 handoff and raw console](nucleus/apple/#raw-console-payload), [AIC v2/v3 driver with RAM tests](nucleus/apple/#interrupt-delivery), [EL1h timer and two-core FIQ invalidation](nucleus/apple/#fast-interrupts), [Arm 16 KiB QEMU boot](nucleus/ports/#aarch64), [SME2 save and restore under SVC, IRQ and FIQ](nucleus/ports/#sme2-startup-check), [T8110 DART tables and scripted flushes](drivers/#apple-dart), [SPRR guard and fixture](nucleus/apple/#permission-remapping), [overlay admission](astral/#elf-admission) | Physical Apple boot, SME task migration and cluster arbitration, physical SPRR, AIC and DART, multi-unit VT-d on physical devices and hardware tests |
| 6.4 · Native storage | [NVMe and VirtIO](drivers/) on QEMU, [x86-64 ECAM discovery and NVMe Oxbow volumes](nucleus/uefi/#nvme-storage) with [remapped MSI-X completions](nucleus/uefi/#vt-d-remapping), flush and recovery, [RTKit negotiation](drivers/#apple-coprocessor-mailbox) and [ANS NVMMU queues](drivers/#ans-storage) with shared 16 KiB DART mappings, Oxbow readback and recovery on a scripted device | Physical VT-d domains and MSI-X, ANS and DART device operation |
| 9.4 · Provisioning | [Signed x86-64 UEFI generations](astral/#signed-uefi-boot), [QEMU BootNext trials and watchdog recovery](nucleus/uefi/#one-shot-boot), [signed AD102 firmware, Apple carveout descriptors and hosted staging checks](astral/#coprocessor-firmware), hosted workspaces and volume tools | Native store administration, physical boot slots, live device transfer and direct workspace mounts on physical devices |
| 9.5 · Aegis | [OCI import](aegis/), Wasm decoding, signed Castore sysroots, [Tier 1 static ELF](aegis/#static-linux-on-nocturne), [dynamic musl and Alpine sed](aegis/#dynamic-musl), [unmodified Alpine BusyBox applets](aegis/#alpine-busybox), [four cooperative threads, futexes, mappings, pipes, epoll and synchronous io_uring](aegis/#threads-and-io), [Chronicle replay](aegis/#recording-a-linux-run), [musl, pthreads and liburing](aegis/#static-musl-check), [Tier 2 Linux guests](aegis/#running-linux-under-qemu) on all three ISAs with [signed GPU channels](aegis/#compute-channels-in-linux) for two Vulkan kernels on modeled AD102 and AGX queues and [Arm EL2 with VHE, RV64-H with Sv48x4 and x86 VMX with EPT and VPID](aegis/#running-linux-under-nocturne-stage-2) under QEMU or Bochs | General shared libraries, Linux process creation, parallel execution and asynchronous DMA in Tier 1, posted interrupts, hardware AIC, GPU passthrough and general CUDA or Vulkan support |
| 10.4 · Native graphics | Vello on Linux, framebuffer output under QEMU, [AD102 GSP-RM and GPFIFO](drivers/#ad102-compute-channel), [AGX compute queues](drivers/#agx-compute-channel) with [UAT and DART translations](drivers/#apple-gpu-address-translation) and [DCP disp0 triple buffering](drivers/#dcp-scanout) on scripted boards. [VesperGlass](vesperglass/#apple-display-model) can display and capture the modeled panel | IOMFB, G16G work commands, actual firmware and shader execution, hardware scanout and physical refresh measurements |
| 10.5 · Desktop suite | [Constellation](vesperglass/#constellation), nine workspaces, tiling, overview, palette, [lenses](vesperglass/#reshaping-views), [feedforward tray](vesperglass/#feedforward-tray), [folder grants](vesperglass/#sharing-a-folder), [Cartograph](cartograph/), GlassTerm [live plots](vesperglass/#sharing-a-live-plot), Folio, Lumen, [Observatory](observatory/) session telemetry, [Keystone](keystone/) profile changes and [Loupe](loupe/) PDF, media and pins | Passkeys, live hardware counters, persistent cross-session views and measured frame time |
| 12.5 · Crucible-Linux | [Pinned Linux devboxes](atelier/linux/), isolated process execution under QEMU or Bochs, transactional Oxbow directories, [mixed Vesh pipelines](services/vesh/#linux-tools), [compiler locations in Folio](vesperglass/#opening-a-linux-compiler-error-in-folio), [explicit display grants](atelier/linux/#capturing-a-linux-window), [Wayland frames over VirtIO](aegis/wayland/#streaming-in-direct-qemu), [live Linux windows](vesperglass/#presenting-a-linux-window), [focused input](aegis/wayland/#focused-input) and [X-Ray text transfer](aegis/wayland/#one-use-selection) | Direct mounts, DMA buffer import and general Linux replay |

## Reproducing checks

Use the [build instructions](README.md#build-and-test-from-vesper-main)
and the [proof prerequisites](proofs/README.md). Run the linked scripts
from the repository root with `sh` or `python3`. Some Python checks need
artifacts prepared by the enclosing shell suite. The complete local
sequence is in [test-all.sh](scripts/test-all.sh). For an exact replay use
the [pinned Vesper revision](tools/vesper.rev) and matching sources.

# Privileged ports

The single-core boards share one [Vesper adapter](src/lib.ves), the
[nucleus](../src/lib.ves), the [event loop](../src/trap.ves) and
[architecture encoders](../../engines/src/hal.ves). The Vesper library
target selects the calling convention. The final link is freestanding,
with no interpreter, dynamic library or host process inside the image.

Console service 4 accepts sub-operation 1 for output and 2 for
nonblocking input. The supervisor samples PL011 or COM1 once, returning
a zero-extended byte or all 64 bits set if the FIFO is empty. The
positive init images verify the empty result before exercising the
rest of the ABI.

In a paired image the initial client can use `invoke(4, 6, 0, 0)` to read
the boot profile. Its low byte identifies the ISA (1 for RV64, 2 for
AArch64 and 3 for x86-64). Standard QEMU images return that byte alone.
The Arm 16 KiB board returns `0x102`, the physical T8132 build `0x202`,
the m1n1 fixture `0x302`, x86-64 UEFI `0x103` and PML5 `0x203`.
Bit 16 indicates active x86 user shadow stacks. Bit 17 reports indirect
branch tracking in the Bochs serial build. The
supervisor checks both reserved operands, rejects unpaired queries and
denies the worker. The profile describes the linked board code. It
confers no authority and provides no hardware attestation.

## AArch64

Use Zig 0.14.1, Python 3 and QEMU with the Arm virt machine. Both the
Cortex-A72 and max CPU models are exercised by the local test.

```sh
python3 scripts/ports.py test aarch64
python3 scripts/ports.py build aarch64
python3 scripts/ports.py build aarch64 --arm16
qemu-system-aarch64 -machine virt,gic-version=3 -cpu max -m 128M \
    -nographic -nic none -monitor none -serial stdio -kernel build/nocturne-aarch64.elf
```

The entry point at 0x40080000 establishes EL1h and erases BSS and the
donated pages before entering Vesper. TTBR0 holds four 4 KiB levels and
ASID 1. Kernel text and data have separate permissions. The privileged
stack has a guard page. Diskless images map only PL011 and GICv3 device pages. The nonsecure physical timer uses PPI 30. Synchronous entry saves
ELR, SPSR, ESR and FAR. Only NZCV and the unprivileged register bank
return to EL0. The serial profile enables FP/SIMD only at EL1.

The optional `--arm16` build writes `build/nocturne-aarch64-16k.elf`.
Use the same QEMU command with that file and `-cpu max`.
The [16 KiB adapter](src/granule.ves) selects the AppleM4Hal page
encoder, configures TG0=10 and checks it by reading TCR_EL1. It uses
the virt board's GIC and UART. Cortex-A72 refuses the image before
running any user code. The 4 KiB logical frame at 0x580000 is backed by
an entire aligned `PhysFrame16K` owned by the same task. No other owner
can use the rest of that allocation. The init task tests its last word,
revokes it, then tests the unmapped boundary at 0x584000. EL1 sends
VAE1IS with VA[55:12] and the low two address bits clear.
This path has no device grants or Apple-specific registers.

The [m1n1 raw console](../apple/#raw-console-payload) uses the same
16 KiB task mapper with a physical layout selected from the firmware
record. The supervisor tracks the physical TTBR0 bases across task
switches and checks each frame-window PTE against the boot donation.
The Apple build reserves the UART for the kernel and takes timer
interrupts as FIQ.

### SME2 startup check

On CPUs that advertise SME2 the 16 KiB image runs a nested
[matrix operation](src/tile.ves) before launching the first task.
QEMU 11.1.3 with `-cpu max` exercises this path. The startup line
reports the streaming vector length in bits. On QEMU 10.0.13 the
same image reports `SME2  unavailable` and continues into the shell.
Set `QEMU_AARCH64` to the desired system emulator and run
`python3 scripts/ports.py test aarch64`. An SME2-capable max CPU
also runs at 256 and 128 bits and with SME disabled.

The [EL1 adapter](aarch64/tile.S) selects a streaming length of at
most 512 bits. An outer guard computes four signed byte products per
32-bit lane. A synchronous SVC enters EL1h again, spills ZA, ZT0
and the streaming vector and predicate banks, clears them and computes
a different result under a second guard. On return the first guard
checks every word of ZA and ZT0, fills all 32 streaming vectors and
16 predicates with distinct values, then arms the physical timer.
PPI 30 delivers an IRQ on virt. The m1n1 payload uses the EL1h FIQ
path. The interrupted operation checks both banks and its matrix
again after the handler computes an independent result.

The [exception frame](aarch64/exception.h) saves all general registers
and the exception return state. The matrix handler also saves FPCR
and FPSR. Startup requires a single timer completion within one second,
checks the cleared spill area and restores VBAR, SMCR and CPACR. The
[QEMU tests](../../scripts/ports.py) remove individual ZA, ZT0, Z31
and P15 loads in four disposable kernels. Each stops before EL0.

This path supports one level of preemption on one processor. User
mode has no SME access. User task migration, shared cluster scheduling
and physical Apple FIQ delivery still need hardware validation.

The init page runs at 0x400000. X10–X12 carry three arguments, X17 the
operation. SVC 0 returns through X10. The task checks denial, donation,
W^X, dynamic page installation, removal, upcall addresses and timer
preemption with live register and stack values. The kernel orders
descriptor changes with DSB ISHST, TLBI VAE1IS, DSB ISH and ISB. The
negative image reads the privileged UART without an upcall installed.
The test requires the exact data-abort syndromes and fault addresses,
as well as the complete serial transcript and PSCI poweroff.

These are boot and trap tests. They do not exercise SMMUv3, overlay
permissions or the optional 52-bit LPA2 layout on physical hardware.

## x86-64

Use a QEMU PC machine with SeaBIOS and the debug-exit device. The build
writes an ELF for debugging and a zero-filled Multiboot v1 binary from
its four checked load ranges. QEMU exits with status 33 on success and
65 on the expected unhandled fault. The script checks both results.

```sh
python3 scripts/ports.py test x86_64
python3 scripts/ports.py build x86_64
qemu-system-x86_64 -machine pc -cpu max -m 128M -display none -nic none \
    -monitor none -no-reboot -serial stdio -kernel build/nocturne-x86_64.bin \
    -device isa-debug-exit,iobase=0xf4,iosize=0x04
```

The legacy IDT path enters long mode with NX and CR0.WP, installs a fresh
PML4 and uses a TSS for the privilege stack. Hardware interrupt 32 is
PIT IRQ0. The only DPL3 gate is INT 0x80, with RDI for the operation,
RAX, RBX and RDX for arguments, and RAX for the result. The trace must show
CPL3 events from user CS and SS. The negative image reads supervisor-only
text. The FRED decoder has a separate wire test. QEMU 10.0.13 TCG lacks
FRED event delivery.

### Tagged address spaces

The board checks CPUID for PCID and INVPCID. When both are available,
it starts from a 4 KiB aligned CR3, enables CR4.PCIDE and invalidates
all old contexts including global entries. The initial task owns PCID 1
and the worker owns PCID 2 for the life of the boot. Switches preserve
cached translations. A changed leaf triggers a single-context INVPCID
for its owner, even when that task is inactive. On other CPUs the board
uses INVLPG and flushes on every CR3 reload.

QEMU 10 TCG exercises the fallback. To exercise tagged translations,
use Bochs 3 with the term plugin and the VGA BIOS installed. Set
`BOCHS` to the absolute path of `bochs-bin` if it is outside PATH.
The following commands run the guest on a Haswell CPU, select Sapphire
Rapids with five-level paging, and check both plus an untagged Core 2.

```sh
bin/nocturne run x86_64 --bochs
printf 'frame put ababa\nvscan aba\n' | bin/nocturne run x86_64 --bochs --la57
python3 scripts/test_bochs_boot.py
bin/nocturne build x86_64 --bochs --archive build/nocturne-bochs.zip
python3 scripts/test_bochs_bundle.py build/nocturne-bochs.zip
```

Look for `Translation  PCID  INVPCID` above the prompt. The Bochs
launcher connects COM1 to a private pseudo-terminal and accepts
interactive input or a pipe. Type `exit` to retire both tasks.
This profile has no device grants or UEFI handoff. Setting `BOCHS`
also includes these checks in `sh scripts/test-ports.sh`.

The [boot workflow](../../.github/workflows/boot-images.yml) runs both
profiles with Debian 13's Bochs 3. Download `nocturne-bochs.zip`,
extract it, and run `python3 -I nocturne/x86_64/boot.py --la57`.
The launcher verifies the selected board and reset ROM and places the
Bochs configuration, logs and image copies in a temporary directory.

### User shadow stacks

When CPUID reports CET shadow stacks, [the board](x86_64/cet.h)
enables CR4.CET and IA32_U_CET.SH_STK_EN. Each user root maps a private
64 KiB range from 0x584000 through 0x593fff. These user pages are NX,
dirty and read-only, the x86 shadow-stack encoding. No alias grants
ordinary writes. Both adjacent pages stay unmapped. User WRSS and
supervisor CET stay disabled. The reflected Linux profile leaves CET
off because several userspace threads share the peer root.

On every IDT entry the board checks the saved PL3_SSP for alignment and
bounds. It restores the pointer belonging to the active translation root
before IRETQ. The built-in task also enables indirect branch tracking on
supporting CPUs. It checks both return addresses inside a nested call
through ENDBR64, waits for a timer across system calls, rechecks SSP
and returns. The Bochs test runs this on Tiger Lake with four levels
and Sapphire Rapids with five, and switches between two independent
shadow stacks in a real Vesh session on Sapphire Rapids. That serial
build enables user IBT as well. Its client and worker use direct branches
for menu rows, Conduit message kinds and Prism predicates. The complete
console suite runs under IBT to catch regressions in those paths.
Other linked capsules can contain indirect jumps to labels without
ENDBR64, so they enable only shadow stacks on supported processors.

### Five-level paging

Run `bin/nocturne run x86_64 --la57` or use `sh x86_64/boot-la57.sh`
in the serial ZIP. The Multiboot entry checks CPUID leaf 7 and sets
CR4.LA57 before enabling paging. Both the boot message and
`prism sysinfo` report PML5. If the CPU lacks LA57, the test port
terminates QEMU with status 67 before entering long mode. The regular
Multiboot and UEFI images use PML4.

The Vesper adapter reads the active paging mode and constructs two
private PML5 roots in pages 3 and 7 of the same 13-page table arena.
Each root has exactly one branch to its own PML4. The console and the
worker keep their low addresses, 4 KiB pages and separate vector state.
Every other PML5 slot starts empty. The port test accesses
`0x0001_0000_0040_0000` at CPL3 and checks both the QEMU page fault
trace and the full fault address delivered to the task. Under PML4
that address would be noncanonical.

Use `python3 scripts/ports.py test x86_64` for both paging depths,
including the unsupported CPU and unhandled-fault cases. To export
the standalone test kernel run
`python3 scripts/ports.py build x86_64 --la57`.

## Display task registers

The [display profile](../display/) permits the 128-bit vector loads used
by Vesper when it lowers a scrolling copy. Both boards save supervisor
state before entering a task and restore it on every trap. The active
translation root selects one of two independent state records. No
user register or address supplies that index.

* Arm preserves all 32 Q registers plus FPCR and FPSR. The profile
  enables FP and Advanced SIMD at EL0. SVE and SME remain disabled.
* x86-64 uses aligned FXSAVE64 and FXRSTOR64 records. Each starts with
  empty x87 tags, control word 0x037f, MXCSR 0x1f80 and clear register
  data. OSXSAVE stays disabled. The serial profile sets CR0.TS at each
  user entry to keep the scalar path independent of these records.

The [paired fixture](../../tests/paired/vector.S) checks clean initial
state and two different rounding modes, high and low vector halves
and the last SIMD register across timer interrupts, IPC and handled
faults. These ports currently use a single processor per machine.

## Permission overlays

The [linear, pinned guard](../src/overlay.ves) selects only key one during
each user entry and restores the prior mask before servicing the trap. The
task accesses the loan under key one, then expects a fault on another page
at 0x581000. On a CPU with PKU or stage-one permission overlays the second
page is present under key two. Without these features, the second page
stays outside the address space. QEMU 10.0.13 max on x86 exercises PKRU
and requires error 0x25. The qemu64 model requires error 4 instead.
Both Arm models used in local testing follow the unmapped path. Hardware
enablement uses ID_AA64MMFR3_EL1.S1POE and TCR2_EL1.E0POE. The architectural
POR_EL0 is S3_3_C10_C2_4.

The boot images use fixed, linked acceptance tasks. Unprivileged writes to
permission registers require additional executable admission and control
flow protections for running foreign code. A post-trap check alone cannot
prevent a task from changing and restoring its mask within one time slice.


## Optional serial storage

Use `bin/nocturne run aarch64 --volume FILE` or
`bin/nocturne run x86_64 --volume FILE` with an existing Oxbow image.
On x86-64, adding `--uefi` selects the [q35 NVMe adapter](../uefi/#nvme-storage).
The following description covers the default VirtIO adapter.
Adding `--write-volume` grants whole-image updates. The Linux launcher
locks the descriptor and attaches that exact inode to QEMU. The
diskless board has neither device mapping nor grant. Only the serial
client holds the selector for the donated page. Neither board can
submit a DMA request for a user-supplied address.

The Arm virt machine places the modern block device at 0x0a000000.
EL1 maps it at 0x09001000 as Device-nGnRE, with both execute-never bits.
The port uses acquire/release operations on the coherent queue page and
system barriers at device transitions. On the PC, the
[PCI validator](../../drivers/transport/src/pci.ves) checks 00:05.0.
The adapter disables decode and bus mastering, checks BAR 4 and maps
its four pages at 0x09001000 with supervisor RW, NX and the uncacheable
PAT selection. It enables bus mastering at DRIVER_OK and verifies that
it is disabled again after reset.

Both boards use the [Vesper controller](../../drivers/transport/src/device.ves).
A page loan remains inaccessible until completion and reset. Failure of
a reset halts the board. The trust assumptions include QEMU's coherent
identity DMA and correct reset semantics. Physical IOMMU confinement
requires a separate hardware implementation.

`bin/nocturne test` checks exact request counts for five grant/device
combinations on each board. It exercises journal wrap, rollback at a
gap, page reuse, cross-task search, reboot and sector failures during
data, record, checkpoint and retirement writes.

The full test passes one volume from RV64 to Arm to x86 and then back
to RV64. The guests create a note, clone it, overwrite the source,
rename the clone and checkpoint. No host mount intervenes. A final
read-only guest and independent host mount must agree on both contents
and the committed generation.

### Optional private broker

On Arm the second VirtIO MMIO device uses its own 512-byte bank at
0x0a000200. Both functions share a privileged Device page. On the PC
the network function is at 00:06.0. Its 16 KiB BAR maps at virtual
address 0x09005000 through four supervisor-only UC pages. Configuration
decoding is separate from the disk function. The driver disables PCI bus
mastering after each reset and bounds each queue notification offset.

Only a linked initial task with a mapped frame can issue network
operations. Both boards reuse the [same queue engine](../../drivers/nic/)
as RV64. The launcher creates an isolated socket pair and gives QEMU
one endpoint. The [host peer](../../scripts/guest_network.py) checks one
origin and consumes the grant when the session ends.

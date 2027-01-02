# Apple firmware handoff

[The extent builder](src/lib.ves) implements the memory part of §4.5.
It takes resolved physical addresses from stage 1. Run
`sh scripts/test-firmware.sh` for evaluator, JIT and native replays plus
the independent page ownership tests. The [16 KiB EL1 board](../ports/#aarch64)
runs under QEMU. It uses the virt board's interrupt controller and UART.
An experimental T8132 raw payload links the same shell and worker with
Apple's AIC, fast timer and debug UART. Physical startup is unverified.

## Input

`layout` takes ten little-endian 64-bit words, a slice of claim triples
and caller-owned output storage.

| Words | Meaning |
| --- | --- |
| 0 | T8132 chip ID (0x8132) |
| 1, 2 | Installed DRAM base and length from /chosen |
| 3, 4 | Usable aperture from the boot arguments |
| 5 | End of all low stage-1 allocations including the live heap |
| 6, 7 | Loaded kernel base and byte length |
| 8, 9 | Linear framebuffer base and byte length, both zero if absent |

Each claim consists of a base, byte count and kind. Use 2 for a
reservation and 3 for a board-authorized MMIO window outside DRAM.
Sub-page reservations grow to cover all their 16 KiB pages. MMIO must
already occupy whole pages. The caller must include every live allocation
outside the protected prefix, including the handoff record itself. Up to
448 claims fit. No register window can create RAM.

## Output

A positive result counts bytes in the canonical [BootExtentWire](../firmware/)
prefix. Zero invalidates the entire output. Supply 24,576 bytes for the
worst case. The result is ordered and coalesced, with 14 as the shift for
every record. Only kind 1 is allocatable. The region outside the usable
aperture, the image, low allocations and all firmware claims stay
reserved. An aligned, unshared scanout can receive kind 4. Any partial
overlap keeps the whole scanout reserved. Holes have no authority.

## m1n1 stage 1

Run `python3 scripts/apple_boot.py` for the two-ELF QEMU test. To build
a relocatable object for an existing [m1n1 checkout](https://github.com/AsahiLinux/m1n1),
use its real headers. This invocation tests the same object before
saving it. The default fixture headers cannot produce an output object.

~~~sh
mkdir -p build
python3 scripts/apple_boot.py --m1n1 ../m1n1 --output build/nocturne-m1n1.o
~~~

The adapter compiles against m1n1 commit
`e7183b6424838460052e637ffd0222bee0804fd7`. Link the resulting object
into stage 1. After m1n1 initializes the ADT, heap and secondary CPUs,
call `nocturne_m1n1_prepare(image, byte_length, entry)` from the payload
dispatcher. Supply an authenticated raw image already occupying a
16 KiB aligned private heap allocation. A successful call returns zero
and installs `next_stage` for m1n1's normal shutdown path. Finish
allocations first. On failure abort the handoff.

The [adapter](adapter.c) checks the ADT header, chip ID and DRAM
properties. It consumes both memory maps, including unrecognized
coprocessor names, and reserves the entire active VRAM region. It
accepts AIC v2 or v3 and the debug UART. It obtains the release slots of
all live secondary cores, selects WFE parking and synchronizes caches.
The only undefined symbols of this object belong to m1n1.

The entry receives the physical [record](handoff.h) in x0 and its used
byte length in x1. x2 through x4 are zero. Stage 1 owns the record and
must keep it readable across the jump. The receiving Vesper `admit`
checks it against the independently linked image and proposed user
memory before returning a 4 KiB PFN. Zero denies admission. The record
carries no cryptographic authentication. The loader and its inputs are
part of the trusted boot path.

Rebuild both the adapter and payload for the `NOCTM4M2` wire format.
The 656-byte prefix carries the AIC version, CAP0, MAXNUMIRQ and
external configuration offsets and three per-die strides after the
parked CPU table. All offsets and strides are byte counts. The event
offset stays at byte 64. Both sides check the register offsets before
any MMIO. The receiver rejects the old 600-byte prefix.

For v2, CAP0 and MAXNUMIRQ are at 4 and 12 and external configuration
defaults to 0x2000. For v3, the ADT must supply `cap0-offset`,
`maxnumirq-offset` and `extint-baseaddress`. Both profiles require
`aic-iack-offset`. Missing `extintrcfg-stride`, `intmaskset-stride`
and `intmaskclear-stride` properties request the packed layout.
An explicit zero or truncated property fails preparation. The loader
leaves external interrupt routing to the firmware.

## Raw console payload

~~~sh
bin/nocturne build aarch64 --m4
cd build/m4/aarch64
sha256sum -c SHA256SUMS
~~~

`nocturne-m4.bin` is the default **stage-2 input** to the adapter above.
It is 0x4c0000 bytes. Supply its first byte as the entry address.
The trusted loader must authenticate the entire file, including zero
padding, place it at a 16 KiB boundary at or above 0x42000000 and
preserve it through the jump. Enter at EL1 or EL2 with translation and
the data cache off. The payload expects exclusive use of the debug UART,
the AIC and the physical timer. It has no APFS installer, Mach-O
signature or standalone iBoot entry. The checksum detects changes to a
local copy. It cannot establish the publisher's identity.

The [entry stub](payload.S) switches from EL2 when necessary. The
[loader](payload.c) validates the record and reserves four contiguous
MiB of ordinary RAM for two tasks. The Vesper board checks each region,
maps the linked kernel at 0x40080000, leaves the stack guard and frame
window absent, and builds separate 16 KiB tables for the two ASIDs.
The executable, read-only and writable pages retain distinct permissions.
Only the transition page has a temporary identity mapping. After the
virtual jump the loader removes it and flushes translations. The
original firmware record and raw copies of the user images remain
outside the tasks' address spaces.

The physical profile expects at most 4,096 active interrupt lines in
total and a register aperture no larger than 16 MiB. External lines
start masked. An EL0 timer FIQ enters the normal dispatcher. The console
polls the Samsung-compatible UART. The other cores remain parked and the
boot core waits for events after `exit`. The physical build identifies
itself to Vesh as `m4`. The QEMU handoff fixture uses `m1n1`. Both report
16 KiB pages in `prism sysinfo`.

The build separately links QEMU test adapters that use PL011 and GIC
Group 0. It runs the same checked Vesh and worker binaries with a
relocated image at 0x46004000 from EL1 and 0x1000004000 from EL2.
The second run reserves a sparse 64 GiB virtual address range on the
host. The negative run leaves only 2 MiB free for the 4 MiB pair.
`session-virt.txt` records the high-address QEMU run. It provides
no evidence of real Apple MMIO or silicon behavior.

## Permission remapping

`nocturne-m4-sprr.bin` is a separate experimental stage-2 image with
the same entry ABI and size. It is intended for a T8132 boot core
under the exclusive control of the Nucleus. The [register adapter](sprr.S)
requires an Apple MIDR with part 0x52 or 0x53, inactive GXF and zero
SPRR configuration. A different CPU, an existing firmware policy or a
failed register readback stops entry. Never use the alternate image
on a system where firmware retains control of these registers.

The [Vesper guard](../src/overlay.ves) selects the permissions for one
EL0 entry. AP, UXN and PXN identify the following permission indices.
Unused indices and all guarded-mode permissions are zero.

| Index | Page | EL1 | EL0 |
| --- | --- | --- | --- |
| 3 | Kernel data and Device mappings | RW | None |
| 10 | Kernel text and temporary transition | RX | None |
| 11 | Kernel constants | R | None |
| 7 | Private data and stack | None | RW |
| 13 | User text | None | RX |
| 15 | User constants | None | R |
| 6 | Donated frame | None | RW for the mapped client only |

The worker has a separate translation root. Its permission mask always
denies the frame index. On each trap the supervisor checks the active
mask, restores zero EL0 permissions and verifies the readback before
dispatch. The ordinary image uses standard Arm page descriptors.

For a QEMU check run `sh aarch64/boot-m1n1.sh --sprr` from the extracted
serial bundle. The fixture runs the same initialization and permission
switches with a memory-backed register bank. It checks every grant
against TTBR0 and the live frame PTE. QEMU enforces the regular Arm
page permissions with WXN enabled. It cannot test the T8132 register
semantics. `session-virt-sprr.txt` records the high relocation. The
build also checks both CPU parts and refuses a lost permission write,
foreign or unsupported CPUs, active GXF, active SPRR and locked policy.

## Interrupt delivery

After admission, give [nocturne_aic_init](aic.h) a zeroed controller,
a private Device mapping of the AIC aperture and three supervisor words
per implemented line. The [Vesper planner](src/aic.ves) uses CAP0 for
the active population and MAXNUMIRQ for register spacing. It checks
six banks on each of up to four dies for overlap, including the IACK
register. An unsupported layout or insufficient storage prevents every
MMIO write. Initialization masks the implemented lines without changing
the firmware's CPU targets.

Resolve an interrupt capability to a nonzero endpoint before calling
`IRQ_BIND`. The kernel owns the event and endpoint fields. A client
cannot select a line using a raw device address. `IRQ_RECEIVE` reads
IACK once and returns the endpoint and a fresh delivery token. The read
auto-masks the source. After clearing it at the device, pass the token
to `IRQ_COMPLETE` to unmask the line. `IRQ_DETACH` masks and removes the
binding, even with an outstanding delivery. Tokens survive detach so a
late completion cannot acknowledge the next owner's event.

The [adapter](aic.c) masks IRQ and FIQ locally, takes a nonblocking
controller lock, and restores DAIF on exit. Retry contention outside
the handler. The Vesper guard requires both masks. Unknown lines,
duplicate deliveries and stale tokens never produce an unmask write.

## Fast interrupts

Install [nocturne_fiq](fiq.S) at the EL1h FIQ vector and reserve
`TPIDR_EL1` for the local [mailbox](fast.h). Call `nocturne_fast_online`
on each target with FIQ masked and a zeroed, pinned mailbox. The call
checks the live affinity and requires a 24 MHz counter. The one-shot
timer uses `CNTP_CVAL_EL0`. Only the EL1 handler clears an expired
timer. A single FIQ may also carry an immediate IPI.

When breaking a mapping, invalidate it locally and call `nocturne_post`
for each other core that could have cached it. A zero result means
the post failed. Keep the frame and address space pinned until
`nocturne_done` confirms every posted ticket. The target acknowledges
only after `TLBI VAE1`, `DSB ISH` and `ISB`. Tickets never wrap and
there is no implicit success on timeout. The caller owns CPU membership
and must prevent hot removal while a request is outstanding.

The Vesper planner uses the Nucleus's M4 translation geometry to
encode a 16 KiB aligned VA and an 8-bit ASID. It selects the local or
global [Apple IPI register](fast-ipi.S) from the two MPIDRs. The FIQ
handler saves all general registers, ELR and SPSR and uses no FP, SIMD
or matrix instructions. It returns to the interrupted context without
scheduling another thread.

## What the QEMU test establishes

The first ELF supplies test ADT, CPU and cache operations to the real
adapter. It checks twenty-seven invalid entries and then jumps through
`next_stage` for both AIC versions. The second ELF checks the record
and [exercises the driver](../../tests/apple/interrupts.c) against a
RAM window before starting the 16 KiB EL1 port. The test covers two
dies, independent mask strides, lock contention, the last partial
bitmap, acknowledgement and detach. QEMU's loader has installed init in
the proposed arena. The test checks its EL0 traps, interrupts and frame
retirement. Separate runs damage the extent count and alias MAXNUMIRQ
with the destructive event read after preparation. Both must stop before EL0.

QEMU virt delivers the actual interrupts through GICv3 and uses PL011
and the stage-1 test stack. The RAM fixture cannot test real bus
side effects, interrupt routing, iBoot or a physical M4. The downloadable Arm image uses
the normal QEMU entry point. The link object by itself is not bootable.

A [second fixture](../../scripts/apple_fast.py) starts two QEMU cores
with distinct EL1 stacks. It routes the physical timer and one GIC
Group 0 SGI to the actual FIQ entry. Core 1 reads a non-global 16 KiB
page while core 0 replaces it 64 times with break-before-make ordering.
The test checks both CPUs' exception counts, rejects 48 MHz and requires
a stale read when a test copy omits the target TLBI. The script checks
the Apple IPI encodings and barriers separately. Only a physical Apple
system can validate that register interface.

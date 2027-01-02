# Nocturne stage 2

[Run a signed Linux image](../../aegis/#running-linux-under-nocturne-stage-2)
with `bin/aegis run --stage2`. This is a separate emulator boot profile.
The existing serial, display and UEFI console images do not load a VM.

* [Vesper](src/lib.ves) consumes one linear `GuestVmCap`. The only producer
  takes its extent count from the board at boot. A single resident CPU
  runs one guest with VMID 1, then returns to the monitor on shutdown
  or fault. There is no pool of reusable guest memory in this profile.
* Each 32 MiB allocation has one [MmuEngine](../../engines/src/lib.ves)
  mapping for its head page. The 16 software records track ownership
  and pending invalidations. The board installs the corresponding
  stage-2 block mappings. Guest RAM is executable as well as writable
  at stage 2. Linux controls individual page permissions in stage 1.
  A software cursor cannot grant a mapping through a different board.
* Only [the board handler](virt/sys/guest.vsys) requires
  `Ffi[GuestBoard]`. Its calls install an extent, enter the guest, remove
  an extent or perform a synchronous fence. After return, Vesper removes
  extents in reverse order and consumes each shootdown after the fence.
  [The transcript test](../../tests/stage2/src/lib.ves) checks every
  address, ordering, VMID and final status, including partial budgets
  and nonzero guest outcomes.

## Arm virt

[EL2](aarch64/boot.S) requires VHE and 16 KiB stage-2 support. The
monitor lives in the first 32 MiB at 0x40000000. Its 16 KiB root table
at 0x40100000 maps RAM from 0x42000000 using level-2 blocks. A single
level-3 table maps device pages for the GIC distributor, the boot CPU
redistributor and PL011. The guest sees its own [device tree](../../scripts/guest_fdt.py)
and invokes PSCI 0.2 via HVC. Linux enters EL1 with interrupts masked.
Exiting EL1 unlinks the device table. EL2 keeps the VMID selected while
`tlbi vmalls12e1is` completes each invalidation.

This adapter is specific to one emulated machine with a trusted guest
kernel. Physical interrupts go directly to the guest. No virtual AIC,
IOMMU, DMA devices, shared storage, or second guest is present.
`python3 scripts/test_stage2.py` boots a freestanding probe in QEMU and
checks the memory limits, MMIO policy and unsupported CPU path.

## RV64 virt

[The H-extension adapter](rv64/boot.S) starts in M-mode with OpenSBI
disabled. PMP grants HS only the finisher, UART and configured RAM.
The HS monitor occupies the first 32 MiB at 0x80000000. Its 16 KiB
Sv48x4 root at 0x80100000 maps each RAM extent using sixteen 2 MiB
leaves and the UART using one 4 KiB page. The VS guest starts at
0x82200000 with the boot hart ID in a0 and its device tree in a1.

The guest receives virtual timer interrupts via Sstc. HS enables
`scounteren.TM` so the Linux vDSO in VU mode can use `rdtime`, then
clears the grant on exit. A small SBI
adapter handles base queries, TIME and shutdown through SRST. Unknown
extensions report unsupported. The guest polls the 16550 UART and
receives no PLIC or disk. After guest shutdown or a fault, HS unlinks
the device subtree and executes `hfence.gvma` for VMID 1 after each
extent removal, then clears `hgatp`.

## x86-64 VMX

The x86 monitor runs on the Bochs 3 Haswell model with its own [reset
ROM](x86_64/reset.S). [The loader](x86_64/boot.S) enters long mode,
requires VMX true controls, four-level WB EPT, 2 MiB leaves and single
context invalidation. It reads a kernel and initrd from a temporary ATA
image. Those bytes go into the donation, separate from the VMCS, host
page tables, register saves and control bitmaps. The guest sees physical
address zero at host 0x2000000. Its kernel starts at guest 0x1000200,
using the Linux 64-bit entry convention and a generated E820 map.

[VM entry and exit](x86_64/vmx.S) save register state on the host side.
The [Vesper policy](src/vmx.ves) limits CPUID results and handles VM
exits. Port bitmaps grant the PIC, PIT, port B and COM1. There is no
guest access to ATA, PCI configuration or the Bochs shutdown port.
The monitor treats a halt with interrupts clear as a terminal stop.
It performs single-context INVEPT and INVVPID after each extent removal
before leaving VMX. This CPU model uses legacy timer interrupts and
does not exercise posted interrupts or multiple vCPUs.

With Debian 13's Bochs 3 and term plugin installed, run the VMX tests
with `BOCHS=$(command -v bochs-bin) python3 scripts/test_stage2.py`.
The tests include a real VM exit from an EPT boundary access. The guest
uses a valid first-stage translation for that address. Emulated CPUs
without VMX are rejected before any guest code executes.

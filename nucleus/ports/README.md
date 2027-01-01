# Privileged ports

The single-core boards share one [Vesper adapter](src/lib.ves), the
[nucleus](../src/lib.ves), the [event loop](../src/trap.ves) and
[architecture encoders](../../engines/src/hal.ves). The Vesper library
target selects the calling convention. The final link is freestanding,
with no interpreter, dynamic library or host process inside the image.

## AArch64

Use Zig 0.14.1, Python 3 and QEMU with the Arm virt machine. Both the
Cortex-A72 and max CPU models are exercised by the local test.

```sh
python3 scripts/ports.py test aarch64
python3 scripts/ports.py build aarch64
qemu-system-aarch64 -machine virt,gic-version=3 -cpu max -m 128M \
    -nographic -nic none -monitor none -serial stdio -kernel build/nocturne-aarch64.elf
```

The entry point at 0x40080000 establishes EL1h and erases BSS and the
donated pages before entering Vesper. TTBR0 holds four 4 KiB levels and
ASID 1. Kernel text and data have separate permissions. The privileged
stack has a guard page. Device mappings are confined to PL011 and GICv3
pages. The nonsecure physical timer uses PPI 30. Synchronous entry saves
ELR, SPSR, ESR and FAR. Only NZCV and the unprivileged register bank
return to EL0. The boot handler enables FP/SIMD only at EL1.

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

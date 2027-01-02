# Apple firmware handoff

[The extent builder](src/lib.ves) implements the memory part of §4.5.
It takes resolved physical addresses from stage 1. Run
`sh scripts/test-firmware.sh` for evaluator, JIT and native replays plus
the independent page ownership tests. The [16 KiB EL1 board](../ports/#aarch64)
runs under QEMU. It uses the virt board's interrupt controller and UART.
Physical M4 startup still requires the Apple board drivers.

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

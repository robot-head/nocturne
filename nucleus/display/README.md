# Boot display

This QEMU port lends one 1024 by 512 XRGB8888 surface to the initial
task. It uses the firmware configuration device only at startup. No
firmware, host window system or graphics API runs in the guest.

[The Vesper driver](src/lib.ves) checks the 64-byte directory entry and
its selector, writes the fixed big-endian configuration and derives an
RW, non-executable block descriptor. [The adapter](ramfb.c) selects
the device, reads up to 256 records, clears the full 2 MiB extent and
submits one DMA write. It installs the leaf only after completion.
An absent device, conflicting grant or failed transfer stops boot before
either task runs. The host and device implementation are trusted.

| Guest | Reserved physical address | Firmware configuration |
| --- | --- | --- |
| RV64 | 0x81000000 | MMIO 0x10100000 |
| AArch64 | 0x41000000 | MMIO 0x09020000 |
| x86-64 | 0x01000000 | I/O ports 0x510–0x51b |

The virtual extent starts at 0x800000 and ends just before 0xa00000.
It belongs only to the initial task. The worker has its own empty
slot. Neither user root grants access to the configuration registers.
The x86 bootstrap switches away from the temporary supervisor mapping
used to clear the pixels. The RV64 port requires two additional PMP
slots and excludes the NVMe test profile.

This device exposes one persistent, directly visible surface.
It provides no fences, VBlank interrupt or guarantee against tearing.
Do not treat the pixels as a trusted path for secret input.

## Reproduce

Run `sh scripts/test-drivers.sh` for selector and placement tests.
Run `bin/nocturne test` for the three boards. The paired test first
omits the device and checks for a boot failure, then attaches it and
checks every pixel through a private QMP socket. It checks that the
surface starts clear and that the worker faults on every attempted
read, including after preemption and address space switches.

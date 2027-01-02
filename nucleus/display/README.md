# Boot display

This QEMU port lends one 1024 by 512 XRGB8888 surface to the initial
task. It uses the firmware configuration device at startup and, on
keyboard builds, to switch the visible surface on F12. No
firmware, host window system or graphics API runs in the guest.

[The Vesper driver](src/lib.ves) checks the 64-byte directory entry and
its selector, writes the fixed big-endian configuration and derives an
RW, non-executable block descriptor. [The adapter](ramfb.c) selects
the device, reads up to 256 records, clears the full 2 MiB extent and
submits a DMA write. It installs the leaf only after completion.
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

QEMU scans out one persistent surface at a time.
It provides no fences, VBlank interrupt or guarantee against tearing.
Do not treat the pixels as a trusted path for secret input.

## Optional keyboard

The graphical Vesh profile can also link a [VirtIO input adapter](../../drivers/keyboard/adapter.c).
The supervisor consumes at most one event on each client trap, including
timer interrupts. A 64-byte FIFO carries ordinary input to the console.
Overflow cancels the partial line and discards input through its terminator.
Only the supervisor
can access the register window and 4 KiB event queue. RV64 selects
`virtio-mmio-bus.2` at 0x10003000 with PMP entry 9. Arm selects the
same bus at offset 0x400 in the privileged transport page. The PC binds
modern function 00:07.0 to BAR 4 at 0xe0020000. No user registers
control a DMA address. The device is reset before returning from the
boot entry point. The board trusts QEMU to honor the descriptor bounds.

## F12 inspection

A fresh F12 press switches to an [inspection view](src/inspection.ves).
The board passes the selector and mapping state held by the Machine
handler. The disk grant comes from the board profile and the broker
indicator from the linked adapter. The task supplies no labels, glyphs,
destination addresses or scanout descriptors.

With a keyboard grant, the client root has two more supervisor-only,
non-executable slots. The worker root has neither.

| Virtual address | Physical address | Supervisor access |
| --- | --- | --- |
| 0xa00000 | Original surface | Read |
| 0xc00000 | Original surface + 2 MiB | Read and write |

The renderer reduces each 2×2 group of client pixels to one dim pixel,
discards the spare byte, and fills the rest of the second surface from
private data. A completed transfer selects this snapshot. The next F12
press returns to the first surface. A failed transfer stops the board.
Auto-repeat and duplicate make events cannot toggle the route. The
keyboard discards other input during inspection. Serial stays live, so
the snapshot can become stale. Close and reopen it to refresh.

The board relies on the emulator to route the keyboard and scan out the
requested buffer. The shell can draw a lookalike on its own surface.
This view provides no physical indicator, attestation, constant-time
credential handling or keystroke timing guarantee.

## Reproduce

Run `sh scripts/test-drivers.sh` for selector and placement tests.
Run `bin/nocturne test` for the three boards. The paired test first
omits the device and checks for a boot failure, then attaches it and
checks every pixel through a private QMP socket. It checks that the
surface starts clear and that the worker faults on every attempted
read, including after preemption and address space switches. Both tasks
must also fault when reading either privileged alias. The terminal tests
compare three QMP inspection captures with a native replay on each board.

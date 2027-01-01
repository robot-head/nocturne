# Serial machine admission

[The Vesper checker](src/lib.ves) has an empty capability ceiling.
`text` accepts the three user segments already checked by the
[capsule loader](../loader/), then compares the expansion of each pair
of user ELFs with the payload in the linked board. It checks the full
gap between the two tasks as well as all padding and zero-fill inside
each task. The board entry, load ordering, placement, flags and extent
must agree with the architecture. For Multiboot v1 it also checks the
address header, every copied segment and every intervening zero range
in the flat image QEMU actually receives.

Success returns the kernel text length starting at offset 4096. Rejection
returns zero. The check establishes placement and equality of the task
images. Publisher identity, authority and the kernel derivation require
separate checks.

`authority` returns the exact serial profile capability mask or zero
for an unsupported configuration. Stable VPKG bits 44, 45 and 46 name
`Ffi[InitialTask]`, `Ffi[Worker]` and `SystemBoot`. The two tasks have
separate call surfaces. The masks also account for the board interface,
MMIO, capability management, address spaces, clock and interrupts.
Whole-volume access entails DMA and file read authority. A writable
grant further requires file write authority. All three targets accept
the diskless, read-only and writable profiles. Only RV64 accepts more
than one hart. The x86-64 signature covers the flat Multiboot image
corresponding to the same grant as the ELF.

Run `sh scripts/test-console.sh` to check the [linked
images](../../scripts/test_machine_image.py), including altered headers,
task substitutions, padding and negative volume configurations.

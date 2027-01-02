# Machine admission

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

`profile` checks the same parameters and four feature bits. A display
requires `Display` (bit 26) and `Dma` (bit 9) even on a diskless board.
AArch64 and x86-64 also require `Isa` (bit 2) for the user vector state.
The grant confers no input, GPU, or filesystem permission. Selecting
the VirtIO keyboard requires both the display and `Input` (bit 27). Both the
publisher and the store must cover every required bit. A single origin
requires `NetBroker` (bit 16) and `Dma` on any board. In the
[Lean model](../../proofs/Machine.lean), zero denotes an offline machine.
A positive value identifies an origin. The service has a separate
identifier, zero for the standard worker. Changing either identifier
or either device flag invalidates an existing decision. The launcher
compares canonical origin strings and complete service descriptors.

Byte 11 of the 32-byte `NSERIAL1` recipe contains bit 0 for the
[guest display](../../vesperglass/terminal/), bit 1 for a broker and
bit 2 for a compiled frame reduction and bit 3 for keyboard input.
Only keyboard profiles carry the `keyboard.json` ABI manifest.
Other bits must be clear. Only broker packages include `nic.json` and
`origin.v1`. The latter holds up to 256 ASCII bytes with no trailing
newline, path, credentials or explicit default port. The package root
covers the origin even when two network boards have identical code.
A display package includes the two additional ABI manifests and font
notice. The verifier checks the complete set of names and modes, then
compares the packaged boards and tasks with a fresh local build.
Regenerate old packages after changing the compiler, model, ABI or code.

Run `sh scripts/test-console.sh` to check the [linked
images](../../scripts/test_machine_image.py), including altered headers,
task substitutions, padding and negative volume configurations.

## Numeric worker descriptions

[The encoder](../../scripts/service_note.py) records a checked Vesh
reduction as a little-endian `NVSRV001` value. The first eight bytes
are the version tag. Bytes 8–11 hold the scan kind (lines, literal or
telemetry), result mask (count and/or sum), input width (3 or 6) and sum
column (255 for count only). Two u16 fields give the number of literal
bytes and number of predicates. They are followed by exactly the UTF-8
literal and the ordered tests. Each test contains a column byte, an
operator byte and a u64 threshold. Codes 1–4 select equality,
greater-than, greater-or-equal and less-than respectively.

The [Vesper wire check](src/lib.ves) requires an exact extent, valid
column numbers, nonempty output and a nonempty needle in literal mode.
Bounds are 4096 literal bytes and 2048 comparisons. The host also checks
UTF-8 and re-encodes the complete descriptor. Projection is resolved to
source column numbers. Equivalent bindings with different variable names
produce the same descriptor. There is no provision for shell source,
compiler switches, runtime filenames, imports or additional grants.

Only a machine with bit 2 includes `service.v1` and `Reduction.lean`.
The signer builds from the descriptor, so the exact transformation
repeats on activation. Admission checks file membership, modes and
contents against local inputs. It reconstructs the worker using the
local templates, compares the full images and replays the local
[reduction theorems](../../proofs/Reduction.lean) with the selected
numeric comparisons and sum column. No Lean source from a package
is compiled. The report includes the descriptor digest and the proof
inventory. The scanner, code generator and machine code remain outside
the row reduction theorem.

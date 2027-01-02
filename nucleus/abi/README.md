# Boot ABI snapshots

These are the native export manifests from Vesper for Nocturne 0.1.0.
The RV64 board uses `rv64.json`. The Arm and x86 adapters expose the
same `board.json`. The user shell uses `bootsh.json` on all three. The
search service uses `worker.json` and imports only `receive_word` and
`reply_word` from its endpoint adapter.
These declarations contain the call shapes and the full set of foreign
symbols. The board link and ELF checks separately validate each target.

Run `sh scripts/test-console.sh` with Vesper and its `vesper-semver`
companion. The test compares all nine fresh interfaces before booting
and asks the companion to reject an altered call signature, foreign
authority and symbol set. Each baseline must match the candidate's
decoded JSON exactly. A compatible addition still requires review of
the linked assembly and the capability boundary. There is no automatic
baseline refresh. A deliberate change should be accompanied by the
updated manifest, matching stubs and new compatibility tests.

The shared board manifest includes `prepare_m4`. Its ten scalar
arguments identify physical tables, five kernel boundaries, the task
arena, the AIC base and span and the UART base. The ordinary 4 KiB
and x86-64 boards reject this call. The m1n1 loader invokes it only
after validating the physical record and before clearing task memory.

The m1n1 adapter and its receiving kernel share [apple.json](apple.json).
The import-free `register_map` export borrows the fixed handoff header
to check firmware offsets without touching MMIO. `controller` derives
the bank geometry from two MMIO observations. `irq` borrows a private
geometry and request, updating line state and a single response. Only
the [Arm adapter](../apple/aic.c) performs the device accesses.
`shootdown` takes a source, destination, ASID and address and returns
the route plus a borrowed two-word output for the IPI and TLBI operands.
Rebuild both sides for
the [NOCTM4M2 record](../apple/handoff.h). Run `python3 scripts/apple_boot.py`
to compare the export manifest and exercise both AIC versions.

The optional [x86-64 UEFI entry](../uefi/) adds `boot.json`. The
firmware adapter borrows map and table bytes and donates output storage
to the import-free Vesper package. The firmware build checks this
manifest separately before linking. Run `sh scripts/test-uefi.sh` with
OVMF installed to check the handoff and packaged disk.

`vesper_boot_remappers` borrows a DMAR table and a PCI requester ID
and takes a four-word output slice. On success it returns the owning
DRHD base and writes the unit bases in firmware order, zeroing unused
words. On failure it returns zero and leaves the output unchanged.
The adapter validates each address against its own MMIO aperture.
The earlier `vesper_boot_remapper` lookup remains available.

The shared `board.json` includes `vesper_hal_tile_entry`, which accepts
a scalar nesting level and returns a scalar result. The tile operations
use the existing `Board` capability. They link to the EL1 adapter only
in the AArch64 16 KiB image, where the check runs before accepting
user calls. In the other profiles they all stop the machine.

The current development snapshot includes the board imports
`worker_text`, `reflection_entry` and `select_space`. The first returns zero
for a single-task image. The second is zero except in a serial pair built
with an explicit peer entry point. In that profile the client sees an NX
alias of the peer at 0x600000. Only the [private arena](../dispatcher/#reflecting-a-peer)
allows the client to write frames withheld from the peer.
The peer never sees the client. Its calls stop at the dispatcher, including
SYSCALL on x86-64. The third accepts exactly the client and service slots in
a paired image. All three assembly adapters must be linked with the new
manifests. Mixing the old stubs with the new kernel is incompatible.

Arm and x86 import `peer_context` under `Board`, and RV64 imports it
under `Virt`. It selects private FP saves and Arm thread pointers when
changing the reflected thread. The other profiles stop on this call.
RV64 also saves `tp` in the integer bank and keeps vector instructions
disabled. Rebuild the board and its matching stubs together when using
this ABI.

The Arm and x86 board manifest also includes the block grant, ordered
register and queue access, timebase, reset, PCI configuration read and
BAR binding imports. The `vtd_window` import opens or revokes a DMA
window on x86-64 UEFI NVMe guests. The `nvme_wait` import checks delivery
of the admin or I/O MSI-X vector. The UEFI object also exports
`vesper_boot_interrupts` for installing or retiring the matching VT-d
routes. The other x86-64 and Arm adapters
stop if called. Rebuild board objects and regenerate any signed
profiles that refer to old binaries before deploying this revision.
The only imported authority remains `Board`.
The Arm adapter stops on an unexpected PCI operation. The x86 adapter
restricts configuration to the designated function and BAR. The release
test rejects an older symbol list even when its scalar exports agree.

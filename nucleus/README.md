# Nucleus

The [allocation-free core](src/lib.ves) owns frame custody, translation,
device loans and capability spaces. The [dispatcher](dispatcher/)
manages runnable capsules. See the [RV64 board](rv64/) and the
[Arm and x86 ports](ports/) for the hardware boundary.

## Apple M4 page and register model

The [AppleM4Hal model](../engines/src/hal.ves) uses AArch64 trap
bytes with a distinct trap type, a 48-bit TTBR0 address space and
16 KiB leaves. Its indices use 11 bits per level and one bit at the
root. A frame number counts whole 16 KiB units. For `TLBI VAE1IS` the
architecture encodes VA bits 55 through 12 even with a 16 KiB granule.
The [flush plan](src/arch.ves) checks 16 KiB alignment and shifts by
12 for the instruction. The shift by 14 in §4.5 computes a page number.

The private pool moves four adjacent bits into a single linear
`PhysFrame16K`. Alignment is relative to physical address zero.
An unaligned donation can still supply individual 4 KiB pages from
either end. Missing rights, a fragmented group and addresses outside
the 48-bit window leave the pool unchanged. The [ZA guard](src/sme.ves)
requires an SME2-capable core and a saved copy of any active array
before it requests streaming mode. The pinned guards unwind in reverse
order. The [16 KiB QEMU startup path](ports/#sme2-startup-check)
performs hardware detection, saves the outer state across a synchronous
exception and verifies it after restoration.

Run `sh scripts/test-engines.sh` for the model and trap types, and
`sh scripts/test-nucleus.sh` for [frame loans](../tests/quads.ves) and
the rejection cases. Run `python3 scripts/ports.py test aarch64` to
exercise [both granules in QEMU](ports/#aarch64). The optional 16 KiB
port takes a whole aligned donation before entering its single-hart
dispatch loop and seals it on failure. A successful exit retires
all four constituent pages together.

The [DMA ring](src/dma.ves) fixes its granule at creation. A 16 KiB
ring reserves 16 aligned IOVAs, accepts only whole `PhysFrame16K`
loans and rejects requests through the 4 KiB and copy interfaces.
Conversely, a standard ring rejects the 16 KiB entry point.
The linear transfer holds the frame while the [continuation](src/escrow.ves)
escrows a 24-byte notification cell. An ordinary completion or an
acknowledged queue drain must precede address revocation. Only a
matching IOTLB fence releases the frame. Cancellation reaps the waiter
and returns all four blocks to their original pool together.

## Capability derivation

A slot index alone conveys no authority. [The tree](src/cdt.ves) checks
the region, live bit and exact generation for each selector. The caller
must also identify the matching nonzero owner. An untyped donor can
delegate pages it still holds, with at most its own rights. Reuse of a
vacant slot advances the tree-wide serial. When the serial reaches
`u64::MAX`, derivation fails. Revocation requires the direct parent and
the return of every page in the subtree, including outstanding loans.

[Lineage.lean](../proofs/Lineage.lean) models the successful transitions.
A mask is a predicate on bit positions. An empty slot can be chosen in
any order. The proof relates each stored ancestry bit to a nonempty path
of live parent links, and each delegated page to a live direct child.
This matters when the new slot number is below the parent's number.

| Property | Checked theorems |
| --- | --- |
| Parent links, strict epoch order and ancestry bits | `pathSound`, `pathComplete`, `acyclic`, `rooted` |
| No new page or right beyond the boot grant | `attenuation`, `rootUnchanged`, `noAmplification` |
| Exact delegation and disjoint siblings after each update | `noOverlap`, `growSafe`, `pruneSafe`, `invariant` |
| Subtree retirement and return of all affected pages | `exactCut`, `noLoan`, `donorSurvives`, `reclaimed` |
| Authority comes from boot or an authorized grant | `provenance`, `uniqueOwner`, `bootAuthority` |
| No stale selector becomes present again | `monotone`, `noResurrection`, `revokedForever` |

Run the [Lean and Logos checks](../proofs/) with the pinned toolchain.

```sh
sh scripts/vesper-source.sh
python3 scripts/test_proof_closure.py ExternalReplay.test_lineage
sh scripts/test-nucleus.sh
```

The [public client](../tests/lineage/src/lib.ves) runs the actual
Vesper operations. Its [differential tests](../scripts/test_lineage.py)
compare results and all eight visible node fields against a separate
model that walks parent links and takes unions of child page sets.
They cover a full 64-slot chain, lower-slot reuse, all 256 rights
masks for each supported kind and selected invalid kinds, wrong owners,
foreign regions, stale epochs and reproducible mixed histories.
These finite checks test the correspondence between the models and
the implementation.

The model assumes trusted boot parameters, caller identity, an accurate
frame availability mask and a single serialized writer. It covers a
superset of the permitted requests. The Vesper code also checks concrete
object kinds, page count and nonempty masks. Failed requests correspond
to stuttering steps. The model proves no claim about instruction
selection or the hardware implementation of the masks.

## Keeping an exact address-space snapshot

The [three engines](../engines/src/lib.ves) export the same 34-word view
through `export_mapping`. Call [`mmu::write_mapping`](src/mmu.ves)
directly when holding a translation table. Supply an exclusive slice of
exactly 34 unsigned 64-bit words. A size mismatch leaves the buffer
untouched.

| Word | Contents |
| --- | --- |
| 0 | Address-space ID |
| 1 | Number of live leaves, from zero to sixteen |
| 2–33 | Pairs of virtual page number and complete PTE in increasing VPN order, followed by zeros |

Accessed and dirty bits belong to the PTE. A row disappears at
invalidation, even while its slot remains unavailable for reuse.
No physical row number, root incarnation, hart set, serial, model
choice or retired data is present. The output contains physical frame
numbers and must stay with an authorized observer. It carries no
capability to restore, alter or access those frames.

For a quick candidate lookup, use the compact `snapshot()`. Always
check the underlying mapping with `equivalent` or compare the exact
views before declaring equality. A matching fingerprint alone is
insufficient.

[Mapping.lean](../proofs/Mapping.lean) defines an address-space quotient
by ASID and permutation of live rows. The proofs cover insertion into
the sorted prefix, exact equality by a single directional walk with
equal row counts, padding, the fixed length, and equality of the
materialized output in both directions. The cache-key theorem holds
for any fixed per-leaf mixing function. This model assumes one live row
per VPN, correct traversal of live entries and faithful word operations.
The [Vesper tests](../tests/mmu/src/lib.ves) exercise all sixteen slots,
including VPNs sharing both hash buckets, reversed insertion, accesses,
invalidation and a destination prefilled with nonzero words.

```sh
sh scripts/test-engines.sh
sh scripts/test-nucleus.sh
python3 scripts/test_proof_closure.py ExternalReplay.test_mapping
```

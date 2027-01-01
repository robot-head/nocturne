# Nucleus

The [allocation-free core](src/lib.ves) owns frame custody, translation,
device loans and capability spaces. The [dispatcher](dispatcher/)
manages runnable capsules. See the [RV64 board](rv64/) and the
[Arm and x86 ports](ports/) for the hardware boundary.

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

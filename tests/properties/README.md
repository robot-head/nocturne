# Generated cases

Run `python3 scripts/properties.py` from the project root. Each fresh
loose-file harness uses the exact kernel CDT or the NVMe completion
declaration from the driver. The runner requires the evaluator to
return true for both `@test(zero_alloc)` boundary cases. It also checks
that Crucible actually ran each set of 64 cases with the cache disabled.

* **Donation** derives a branch and page from generated region IDs,
  discontiguous masks and rights. It checks overlapping grants, a partial
  revocation, ownership, stale selectors and slot reuse with a fresh epoch.
* **Fields** derives arbitrary host integer fields and compares the
  encoded bytes with independent little-endian loads. Vesper's endian
  storage types such as `u32le` do not conform to `Arbitrary`.
* **Wire** feeds scalar choices into that same encoder, compares every
  decoded field via the real checked wire view and requires rejection of
  a truncated record and a nonzero reserved word.

These are deterministic bounded tests. The zero-allocation annotation is
a compiler check. It does not measure hardware cycle counts.

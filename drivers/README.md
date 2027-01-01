# Driver contracts

Run `sh scripts/test-drivers.sh` with `VESPER` set to the compiler path.
This package has an empty capability ceiling. A board supplies ordered
access to device memory. Wire routines receive already-bounded byte slices.

- NVMe uses one PRP for 1–8 logical sectors. The interrupt path takes an
  exact 16-byte CQE. It checks reserved bits, SQID and head, then submits
  the CID, controller incarnation, phase and status to the Nucleus ring.
- VirtIO uses a 16-entry split queue with direct descriptors. Check all
  descriptor indices, direction ordering, posted ranges, cycles and the
  wrapping used index. Modern devices must offer VERSION_1.
- The initial network profile accepts Ethernet with unfragmented IPv4 and
  UDP, an MTU of 1500 and no IP options. The decoder checks IP and present
  UDP checksums. The returned payload range excludes Ethernet padding.

The replay uses independent command bytes and packet fixtures. Its
successful execution does not certify a hardware interrupt stack bound.

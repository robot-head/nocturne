# Firmware handoff

The [extent decoder](src/lib.ves) accepts a version-one UEFI memory
map with a caller-supplied descriptor stride. It sorts disjoint ranges
and writes 24-byte, little-endian `BootExtentWire` records. A zero
result invalidates the whole output. Descriptors can be 40 to 256
bytes, aligned to eight bytes. The table holds at most 1,024 entries.

Only ordinary conventional memory becomes RAM. Runtime, loader, ACPI,
protected and unknown types remain reserved. Device windows have their
own type. The coverage check validates the entire table, including
reserved bytes and the 52-bit physical address ceiling, before approving
one contiguous interval. The requested and encoded granularities must
match. The Intel table uses 4 KiB. A 16 KiB table rejects individual
4 KiB slices, as required for Apple DART.

The [ACPI reader](src/acpi.ves) validates both RSDP checksums, table
lengths and checksums. It counts enabled Local APIC and x2APIC entries,
ECAM windows and DMA remapping hardware units. These are discovery
records. Enabling an IOMMU or granting DMA access requires a separate
driver transaction. The `ecam` lookup rejects overlapping physical
windows and duplicate segment and bus ranges. It uses the MCFG base
relative to bus zero, adds the BDF offset and returns one function's
4 KiB configuration page or zero. The q35 [firmware adapter](../uefi/)
checks the host bridge and the designated 00:05.0 slot at that location.
The 256-window limit bounds the pairwise checks.

For the NVMe profile, `remappers` accepts up to four segment-zero
DRHDs with 4 KiB registers, 39-bit addressing, interrupt remapping
and a total of at most 256 direct scopes. It validates the whole table
before returning an owner and writing the register list. A direct
endpoint wins over the optional final include-all unit. IOAPIC and
HPET scopes reserve requester IDs without supplying a PCI route.
Repeated register pages, conflicting scopes, bridge paths, other DMAR
records and reserved-memory exceptions fail the lookup. The
[VT-d encoder](src/vtd.ves) accepts eight aligned, empty pages disjoint
from the queue. It builds a scalable root, one context for 00:05.0,
one PASID entry and a three-level second-level page table. The empty
domain has no DMA mappings. Only the [register adapter](../uefi/remap.c)
can activate it. The tests compare all 4,096 words with independent
fixtures after each open and revoke operation.

Run `sh scripts/test-firmware.sh` to check the Vesper package, compare
native behavior with independently encoded maps and ACPI tables, and
exercise all unit masks and owners against [scripted registers](../../tests/firmware/vtd.c).

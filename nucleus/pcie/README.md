# AD102 PCIe aperture

The [configuration walker](src/cap.ves) accepts one 4 KiB segment-zero
ECAM snapshot of a quiescent RTX 4090 function (`10de:2684`). It follows
the PCI Express extended capability list from offset `0x100`, checks each
link once, and finds the BAR1 entry in capability `0x0015`. A visited
bitmap catches cycles and links into the middle of a Resizable BAR record.
The target is the endpoint. The host bridge must already own an exclusive
prefetchable window that covers it.

The [capability and control registers](https://github.com/torvalds/linux/blob/v6.14/include/uapi/linux/pci_regs.h)
represent sizes in powers of two starting at 1 MiB. The 24 GiB frame
store in §4.5 needs a 32 GiB BAR (encoding 15). The profile rejects a
function that cannot advertise this size. The map returned to the
[AD102 driver](../../drivers/#ad102-compute-channel) has three ranges.

| BAR1 offset | Extent | Use |
| --- | --- | --- |
| 0 | 24 GiB less 256 MiB | Page-aligned client mappings |
| `0x5f0000000` | 256 MiB | WPR2 firmware reservation |
| `0x600000000` | 8 GiB | Unbacked, never mapped |

The [state machine](src/lib.ves) disables decode, changes the size, writes
the high and low address registers and checks the full base before enabling
memory decode. It writes only the low 16 bits of PCI command/status.
Each write requires an acquired readback. The board must attest VT-d
remapping for the same requester ID, domain, PASID and epoch before bus
mastering can start. The CPU aperture, GPU virtual addresses and DMA
addresses are independent spaces.

Shutdown clears bus mastering and decode before invalidation. A missing
fence retains the grant. A failed write or inconsistent readback quarantines
the function and requires a board reset. No automatic retry can issue a
second write of uncertain status.

Run `sh scripts/test-firmware.sh` and `python3 scripts/test_nv_ad102.py`.
The [adapter](../../scripts/pcie.py) works with a scripted ECAM function.
The QEMU q35 NVMe image does not contain an AD102. Physical PCIe rebalance,
PAT write-combining, bridge allocation and remapper programming for this
device still require hardware integration.

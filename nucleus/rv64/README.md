# RV64 virt board

The target is QEMU `virt`, RV64GC with Sv48, Sstc, a 10 MHz timebase and
128 MiB RAM. Boot directly with `-bios none`. The ELF uses the LP64D calling
convention and has four fixed, page-aligned load segments. The Vesper C ABI
library backend uses the `riscv64gc-unknown-linux-gnu` triple. LLD links the
reachable sections statically with the board code. The kernel has no C
runtime, system linker, SBI or hosted syscall dependency.

From the repository root, set `VESPER` to the Vesper executable and install
Python 3, Zig 0.14.1 (or the `ziglang==0.14.1` Python distribution) and
`qemu-system-riscv64` (tested with 9.2.4).

```sh
sh scripts/test-rv64.sh
python3 scripts/rv64.py build --harts 2 -o build/nocturne.elf
qemu-system-riscv64 -machine virt -cpu rv64 -m 128M -smp 2 \
  -nographic -monitor none -serial stdio -bios none -kernel build/nocturne.elf
```

Use the hart count selected at build time. Hart 0 waits for every configured
peer to join. The test boots one, two and four harts and independently
checks the UART transcript and the QEMU trap log. A second image deliberately
faults on the supervisor UART with no upcall. QEMU must report **14** for
this negative control. `QEMU_RV64` overrides the emulator path.

## Boot and custody

1. `arch/start.S` configures PMP for the first 4 MiB of DRAM, the UART
   and the SiFive test finisher. Paired boots add one 2 MiB PMP region
   for the worker at `0x80400000`. Hart zero clears the private tail of
   each slot before entering S-mode. Higher-priority TOR entries deny physical access to
   both the donation and its neighbor. The supervisor clears BSS and calls
   `prepare`.
2. Vesper builds four levels of Sv48 tables, excluding the stack guard,
   supervisor aliases of the user frames and unused DRAM. One task starts
   in U-mode at `0x400000` with a single 4 KiB RX code page, RW stack below
   `0x600000` and an initially absent loan window at `0x580000`. The
   adjacent domain at `0x581000` has a present PTE. Its read must cause a
   PMP load access fault (5), distinct from a missing mapping (13).
3. `arch/trap.S` switches via `sscratch`. The supervisor owns the register
   image, saved PC, cause, status and trap value. It initializes status on
   every return and keeps vector state disabled. Only ASID 2 in a
   reflected pair enables F/D. On each trap the adapter saves all
   32 floating-point registers and fcsr in a private bank, clears FS,
   and restores the selected bank before returning to the peer. Sstc interrupts
   increment the task's tick count. Additional harts service fence requests.
4. The `Machine` linear effect holds the register image in handler state.
   The initial task can derive one read/write capability. Mapping retains
   the linear backing frame across user execution. A linear guard grants
   the PMP window only across one user entry. The machine-mode call accepts
   fixed data permissions at a single supervisor call site and fences each
   change. The trace must show exactly one U-mode trap per pair of calls.
   Unmapping clears the
   hardware leaf and requires an address- and ASID-specific `sfence.vma`
   on every joined hart before frame reuse. A missing peer stalls reclamation.
5. Task exit tears down any remaining mapping, revokes the child and
   checks that the donation is whole. The board writes the status to
   the finisher. The startup code, assembly and QEMU device semantics are
   trusted. The checks exercise this image and do not prove its refinement.

## Initial task ABI

Use `ecall`, with the operation in `a7`, arguments in `a0..a2`, and result
in `a0`. Operation decoding rejects high bits. Other registers are preserved
except on a fault upcall. A selector has the low six bits of its slot and
the grant epoch above them. It is local to this one task.

| a7 | Arguments | Result |
| --- | --- | --- |
| 1 | root 0, rights 3 | Retype the donation and return its selector |
| 2 | selector, window, rights 3 or 0 | Map or unmap the window, returning 0 |
| 3 | selector, 0 for read or 1 for write, sector 0 | Test image only. Lend the mapped window for one 512-byte block |
| 3 | selector, 2 for read or 3 for write, block | Lend the mapped window for one 4 KiB volume block |
| 3 | selector, 4, 0 | Discover the whole-volume grant |
| 4 | 0 | Yield and read the timer tick count |
| 4 | 1, byte | Write one byte to the console |
| 4 | 2 | Read a byte or return all ones if empty |
| 4 | 3, status | Exit with the low byte of status |
| 4 | 4, aligned user code address | Register a one-shot load/store fault upcall |

An upcall receives cause, fault address and saved PC in `a0..a2`.
The normal image grants no ring or pod authority. Status 13 denotes
denied authority, 22 an invalid argument and 38 an unknown operation.


## VirtIO block test

The test command also builds a separate two-hart image with a one-sector
disk capability and creates a private 1 MiB raw backing file. The user
task tests denial for sector 1, reads sector 0, changes its first and last
words and writes it back. The host checks **all** disk bytes afterwards.
The ordinary build command never enables this test capability.

Before device access the kernel removes the user PTE, fences all joined
harts, and lends the unmapped frame to the queue. The board negotiates a
modern split queue on VirtIO MMIO bus 0 and posts three descriptors.
A used entry must carry the expected head and byte count. The board must
also complete a reset before returning, including after a timeout. The
kernel remaps the frame only after loan retirement. This target trusts
QEMU's coherent identity DMA and device reset semantics. Its software
IOVA checks cannot constrain a rogue bus master without an IOMMU.

## Whole-volume VirtIO

The 4 KiB operations require an independently linked volume grant. The
one-sector test and NVMe images refuse them. The initial task must hold
a valid selector and mapping even to query the volume. On success the
upper bits are `0x4f580000`, the low 13 bits are the count of complete
4 KiB blocks (11–4096), and bit 15 means writable. A block number is
relative to the start of the image. The device capacity and block count
are checked before the board translates that index to a 512-byte sector.
A changing configuration generation invalidates the capacity sample.

A write requires a writable device and `VIRTIO_BLK_F_FLUSH`. After the
device returns the used entry for the data, the driver reuses descriptor
zero to submit a header and status for FLUSH. It requires the second used
entry and a successful status before reporting success. Any failure ends
in reset before the loan returns. As with all storage errors, a failed
operation might already have modified the medium.

`bin/nocturne test riscv64` exercises a [two-hart test task](../../tests/block/volume.c)
against disposable disks. It compares every byte and checks the QEMU
completion count for absent, read-only, mismatched and writable grants.
The [host adapter](../../scripts/guest_disk.py) takes the same exclusive
lock as Oxbow, verifies a regular image and passes a descriptor to QEMU.
Renaming the file cannot substitute another image after validation.

The [Vesh tests](../../scripts/volume_boot.py) also boot a read-only
and a writable session. They mount guest-created data on the host,
reboot through journal wrap and exercise a one-data-page device. QEMU
`blkdebug` injects I/O failures at data, journal, checkpoint and
retirement sectors. The test compares the write trace to the expected
ordered LBAs and verifies the recovered contents after each error.

## PCIe NVMe test

The same test command boots two additional two-hart images with an NVMe
controller at PCI 00:01.0. This requires QEMU system emulation with PCI,
NVMe and its log trace backend. QEMU 9.2.4 exposes the six device event
types checked by [the harness](../../scripts/rv64.py). The two images
have separate PMP grants for exactly one ECAM page and two BAR0 pages.
Those are mapped only in supervisor mode. The VirtIO page is absent.

The [driver](src/nvme.ves) assigns BAR0 with bus mastering disabled.
It checks the controller profile and uses five dedicated zeroed pages
for two submission/completion queue pairs and Identify data. Identify
Namespace must report 512-byte LBAs without metadata. The admin path
negotiates one queue pair and creates contiguous 16-entry queues. Both
the admin and I/O paths validate the phase, command ID, queue ID,
submission head, reserved word and completion status. A command uses the
original DMA loan descriptor and the shared [wire encoder](../../drivers/).
Writes request force unit access. The board polls one command at a time.
The test checks the controller command order and the LBA and byte count
in QEMU's trace, as well as the traps, serial transcript and entire disk.

The second namespace uses 4096-byte LBAs. The expected trace has only
controller start, Identify and controller stop. The user page and disk
remain unchanged. On either path the board waits for CSTS.RDY to clear
and confirms PCI bus mastering is disabled before returning. A failed
reset halts with the loan outstanding. This is a coherent QEMU transport
with a fixed device and queue layout. It has no physical IOMMU isolation,
hotplug, interrupt-driven scheduling or concurrent command submission.

### Private broker device

A network build maps the second VirtIO MMIO function at 0x10002000 in
supervisor space. Machine entry sets PMP entry 8 to one RW, non-executable
4 KiB page and checks the configuration readback. The UART aperture
stays at 4 KiB unless storage was granted as well. A PCI NVMe test image
cannot take the network grant because it already uses this virtual page.

Only the initial task can submit a [broker transaction](../../drivers/nic/).
It needs its own live frame selector and a mapping. RingSubmit operations
5 through 9 query availability, start an empty mailbox, append a word,
submit the request and read a reply word. The device only sees the
supervisor's two dedicated queue pages. A normal boot links an inert
adapter and leaves the network page out of the supervisor mappings.

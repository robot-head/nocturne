# x86-64 firmware boot

This is the QEMU q35 port of the firmware path in §§4.5 and 6.4.
Start with the [download guide](../../README.md#run-an-actions-build)
or build from a checkout with Vesper, Python, Zig 0.14.1, Binutils,
`qemu-system-x86_64` and OVMF.

~~~sh
bin/nocturne run x86_64 --uefi
bin/nocturne build x86_64 --uefi --archive build/nocturne-uefi.zip
cd build/uefi/x86_64
sha256sum -c SHA256SUMS
printf 'prism sysinfo\nprism pulse-top\n' | python3 boot.py
~~~

On Ubuntu 24.04 the launcher finds the non-Secure-Boot OVMF files in
`/usr/share/OVMF`. For other installations set both `OVMF_CODE` and
`OVMF_VARS` to a matching pair. The launcher gives each session a private
copy of the variable store. It waits for the shell before forwarding
piped input, then sends `exit`. When typing, wait for `vesh>` and enter
`exit` to retire the tasks and stop QEMU.

## One-shot boot

The [Astral trial command](../../astral/#ab-trials-in-qemu) exercises
§9.4 using a private 18 MiB GPT disk. Its protective MBR, mirrored GPT
tables and FAT16 ESP contain two checked loader and payload pairs named
`EFI/NOCTURNE/GEN-NNNN.EFI` and `GEN-NNNN.BIN`. The command creates the
disk from the exact admitted bytes and attaches it read-only to QEMU.

1. OVMF boots the [selector](selector.c) at the removable-media path.
   It checks for the [QEMU launcher marker](slots.h) via fw_cfg, requires
   a GPT device path and refuses occupied option numbers or a pending
   BootNext. Only the VM's private variable store is writable by firmware.
2. The selector writes `Boot7A50` as the first BootOrder option, preserving
   existing entries behind it. It prepares `Boot7A51` for the trial,
   publishes BootNext last and requests a cold reset. The stable choice
   is the actual active root even when the two numbers are nonconsecutive.
3. OVMF consumes BootNext and passes the generation number to its loader.
   A rejected trial returns to firmware for the stable option. A trial
   that leaves firmware arms an emulated IB700 for 30 seconds. The first
   ring-3 dispatch disarms it. A stalled supervisor resets into the stable
   option. A later hang times out in the host check and leaves the old
   profile active.
4. The command discards the temporary disk and variable store. Only an
   admitted, successful trial can change the persistent Astral profile.

The selector and launcher are local platform code. The signed package
binds the per-generation application and payload. The QEMU marker limits
where the selector runs and provides no authentication. This path has
no physical firmware installation, Secure Boot or on-device power-loss
guarantee. The ZIP tests cover success, a rejected payload and watchdog
recovery from a test payload that halts at entry.

## From the partition to Vesh

1. The [disk writer](../../scripts/efi_disk.py) produces a 17 MiB raw disk
   with one FAT16 EFI System Partition. QEMU exposes it read-only. OVMF
   loads the removable-media program `EFI/BOOT/BOOTX64.EFI`.
2. [The loader](loader.c) reserves the fixed 6 MiB board region at 1 MiB.
   It reads `EFI/NOCTURNE/NOCTURNE.BIN` from the same volume, checks the
   exact length and CRC32, locates the ACPI 2.0 root, and exits boot
   services with a fresh memory map key. An expired key triggers a
   bounded retry. No firmware protocol is used after a successful exit.
3. [The long-mode entry](../ports/x86_64/start.S) and [adapter](handoff.c)
   check the handoff before replacing the firmware's identity map.
   [Vesper](../firmware/) validates up to 1,024 disjoint extents and
   confirms that the entire board region is reserved. ACPI tables must
   fit inside firmware ACPI memory. The port checks the root, XSDT,
   MADT, MCFG and optional DMAR before printing the counts. On q35 the
   host bridge must identify as 8086:29c0 at the start of the ECAM
   aperture at 0xe0000000. The port reports a QEMU NVMe controller on
   00:05.0 only if its class, device ID and header match.
4. The common board entry installs the kernel and user mappings and
   starts the two guest tasks. The [console](../../services/vesh/console/)
   includes Prism, Folio and the Lumen frame reader.

This profile uses one virtual CPU, COM1, the PIC and the PIT.
The storage variants require QEMU's scalable Intel IOMMU emulation.
The default boot grants no data volume, network or display. Use this experimental
unsigned image only in QEMU. Checksums detect damaged files and do
not verify who produced the disk.

## NVMe storage

The ZIP contains three read-only boot disks. The launcher defaults to
the disk without a storage grant. With `--volume` it uses `nvme-ro.img`
and opens the data file read-only. Adding `--write-volume` selects
`nvme-rw.img` and gives the guest write access to the whole named data
file. The launcher holds an exclusive lock until QEMU exits. The data
file must be a regular file of 11 through 4,096 complete 4 KiB blocks.

~~~sh
python3 boot.py --volume evening.oxbow
cp evening.oxbow notes.oxbow
printf 'oxbow put note "evening sky"\n' | python3 boot.py --volume notes.oxbow --write-volume
printf 'oxbow get note\n' | python3 boot.py --volume notes.oxbow
~~~

The [port](../ports/src/nvme.ves) checks the ECAM function, preserves
the OVMF BAR0 assignment and maps the configuration page, four BAR pages,
the local APIC and the VT-d register page as supervisor-only, uncached
and non-executable. The
[queue driver](../../drivers/transport/src/nvme.ves) uses namespace one,
512-byte LBAs, a single 4 KiB PRP and MSI-X completions. The only
data PRP is the donated task frame. The five private queue and identify
pages are separate.

### VT-d remapping

The [adapter](remap.c) admits up to four segment-zero DRHD pages in
the 16 KiB aperture starting at 0xfed90000. It maps only the pages
listed in the validated DMAR. A direct endpoint scope takes priority
over a final include-all unit. The guest checks every remapper's
features and initial state before writing any of their registers.

Each unit has its own invalidation queue and completion word. The
adapter arms unrelated units first with empty translation and interrupt
tables. Only the unit responsible for 00:05.0 receives the NVMe tables.
The driver checks each unit's translation, interrupt and queue registers
before and after changes to the NVMe tables. QEMU 8.2 omits the
descriptor width bit on reads of IQA. The adapter accepts this only
after a 256-bit descriptor batch completes with the expected head and
status write. It checks the queue base and size and requires the full
readback to stay constant for each unit. It enables queued
invalidation, scalable translation and interrupt remapping on every unit
before the controller can enable bus mastering. The guest prints
`VT-d  scalable=1  QI=1  IR=1  NVMe=00:05.0` before the shell starts.
The [page table](../firmware/src/vtd.ves) permits DMA only from
00:05.0 with PASID zero. Each linear `VtdDomainGrant` spans one operation.

| Operation | Pages the controller can read | Pages the controller can write |
| --- | --- | --- |
| Identify | Admin submission | Admin completion, Identify |
| Read volume | Both submissions | Both completions, Identify, donated frame |
| Write volume | Both submissions, donated frame | Both completions, Identify |
| Revoked | None | None |

The supported QEMU controller advertises a 65-entry MSI-X table at
BAR0 + 0x2000 and pending bits at BAR0 + 0x3000. All but the first
two entries stay masked. Admin commands use interrupt index 0. Reads,
writes and flushes use index 1. Only the required routes are present
for each operation. Both interrupt remapping entries require the exact
requester ID 00:05.0 and select physical APIC 0. The guest prints
`MSI-X  admin=224  io=225  APIC=0`.

The [x86 wait](../ports/x86_64/nvme.S) masks the PIC, briefly allows
interrupts and acknowledges the matching vector through the local APIC.
Each interrupt has a deadline of 2³⁵ TSC ticks. A separate batch limit
also bounds the wait if the clock stalls. The deadline leaves room for
asynchronous writes and host flushes while QEMU executes guest code.
The queue driver then checks the phase, queue, head, command ID and
status in the CQE. A missing interrupt triggers reset even when a CQE
is present. An unexpected vector stops the guest. The
[storage test](../../scripts/test_uefi.py) also limits the emulated
drive to 1 KiB/s for a write and checks the result from the host.

The driver resets the controller, verifies that bus mastering stopped,
masks MSI-X and removes the leaves and interrupt routes. It waits for
queued context, interrupt-entry and global IOTLB invalidation
with both drains and checks the completion sequence and queue head
before returning the frame. A submission timeout invalidates the mount
and leaves write status uncertain until recovery. A missing remapper,
remapping fault or failed reset stops the guest. This is a coherent,
single-CPU QEMU profile.

QEMU q35 provides a single unit at 0xfed90000. The
[register fixture](../../scripts/test_vtd.py) links the same UEFI handoff,
queue producer and Vesper tables against scripted MMIO. It covers all
32 possible nonempty unit sets and owner choices, repeated queue wraps,
incorrect register values, missing completions and faults on a second
unit. Physical hardware, PCI bridges and multicore IRQ distribution
remain untested.

## Reproduce the checks

Run `sh scripts/test-firmware.sh` and `sh scripts/test-uefi.sh` at the
repository root. The second test builds and boots the actual disk,
extracts the ZIP away from the source tree, tests both presence and
absence of Intel remapping hardware and checks that the disk is
unchanged. It then changes a byte in a private copy. Both the launcher
and the EFI program must independently refuse it.

The build also inspects QEMU's VT-d and NVMe traces. It verifies each
grant's requester, page addresses, access bits, MSI-X messages, interrupt
indices, destination, vectors and invalidation order.
It requires a write
and flush for the data and again for the journal. The archive tests
edit a frame in Folio, save to a disposable volume and reopen it from
the host and a fresh read-only guest. They reject a substituted boot
program, an already locked data file and symbolic links.

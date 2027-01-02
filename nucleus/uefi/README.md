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
Discovering an ACPI remapping unit does not turn on DMA isolation.
No data volume, network or display is granted. Use this experimental
unsigned image only in QEMU. Checksums detect damaged files and do
not verify who produced the disk.

## Reproduce the checks

Run `sh scripts/test-firmware.sh` and `sh scripts/test-uefi.sh` at the
repository root. The second test builds and boots the actual disk,
extracts the ZIP away from the source tree, tests both presence and
absence of Intel remapping hardware and checks that the disk is
unchanged. It then changes a byte in a private copy. Both the launcher
and the EFI program must independently refuse it.

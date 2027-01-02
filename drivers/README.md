# Driver contracts

Run `sh scripts/test-drivers.sh` with `VESPER` set to the compiler path.
This package has an empty capability ceiling. A board supplies ordered
access to device memory. Wire routines receive already-bounded byte slices.

## Apple DART

[The T8110 driver](dart/) admits one cold stream per grant. It probes
the granule, address widths, stream count and protection state before
building 16 KiB page tables. The [register layout](https://github.com/torvalds/linux/blob/v6.19/drivers/iommu/apple-dart.c)
and [DART2 leaf format](https://github.com/torvalds/linux/blob/v6.19/drivers/iommu/io-pgtable-dart.c)
support an extra root page above 36 VA bits. Each grant reserves one
exclusive physical pool and up to eight consecutive leaf tables in a
single 64 GiB window. The physical offset of each DMA page is fixed.
No other page in that pool is made accessible by a loan.

Maps and drains both flush the stream. A device can use a receipt only
after the matching flush completes with the expected root and permissions.
An invalidation timeout, configuration change or fault leaves the stream
disabled and the grant reserved. Callers quiesce their device before a
drain. Closing a stream requires returning every lease.

Run `python3 scripts/test_dart.py` for the [scripted register bank](../scripts/dart.py).
It records the ordering of barriers and walks the generated page tables
for transfers. Physical cache maintenance, MMIO and fault interrupts
still require board testing.

## Apple coprocessor mailbox

The [RTKit driver](rtkit/) supports the ASC power and endpoint exchange
for protocol versions 11–12. The [hosted adapter](../scripts/rtkit.py)
accepts an independently observed [t8132 firmware bundle](../astral/#coprocessor-firmware).
`Mailbox.start_ans` checks the measurements before returning the wake
message. A board sends that message and calls `pump` to negotiate a
session. Chorus projects the request and receipt through NucleusHost,
AscMailbox and AnsRtKit. The driver separately checks each intermediate
message and keeps the epoch across shutdown and recovery.

The two physical 64-bit lanes follow the
[m1n1 RTKit layout](https://github.com/AsahiLinux/m1n1/blob/e7183b6424838460052e637ffd0222bee0804fd7/src/rtkit.c).
The manuscript's eight-byte `RtKitMsgWire` carries the compact readiness
receipt inside Nocturne. Its fields hold the started system mask, AP
power acknowledgement and protocol version, optional application
endpoint and its companion, if any. An endpoint number of zero requests
only system endpoints. AGX uses the pair `0x20` and `0x21`. DCP pairs
`0x20` with `0x23` for disp0 or `0x37` for IOMFB. The driver checks
that the ASC advertised both endpoints, orders their startup and binds
the pair into the readiness receipt. A message on an ungranted
application endpoint forces reset.

CrashLog, Syslog and IOReport each have a separate 1 MiB scratch
aperture. Requests count 4 KiB units. The adapter must install zeroed
16 KiB DART mappings before sending an address. A second CrashLog buffer
request, bad endpoint, malformed setup or timeout blocks this session
until reset. A successful stop waits for both power acknowledgements.
Both paths require a matching DART invalidation before reuse.

Run `python3 scripts/test_rtkit.py` after `sh scripts/vesper-source.sh`.
The tests use scripted devices. Physical mailbox interrupts, DART map
and reset confirmations still require a board adapter and hardware.

## ANS storage

On Linux, the [Vesper ANS driver](ans/) can drive a [file-backed
T8132 model](../scripts/ans.py) through the ordinary Oxbow mount.
Use the [signed Apple firmware descriptors](../astral/#coprocessor-firmware)
and the corresponding independent handoff directory. The driver checks
the measurements before opening the image. The following commands write
an example file and reopen it through the regular host adapter.

~~~sh
bin/oxbow demo.oxbow new --blocks 64
printf 'evening sky' | bin/oxbow demo.oxbow --ans-model "$STORE" "$ROOT" "$HANDOFF" put note
bin/oxbow demo.oxbow --ans-model "$STORE" "$ROOT" "$HANDOFF" checkpoint
bin/oxbow demo.oxbow get note
~~~

The adapter negotiates RTKit power, maps three scratch buffers and
checks the boot status before installing six disjoint 16 KiB queue
pages. Both devices share one [DART stream](#apple-dart). The storage
peer walks the submission and NVMMU pages as a reader, the completion
pages as a writer and each data frame only in its granted direction.
Following the [m1n1 ANS register layout](https://github.com/AsahiLinux/m1n1/blob/e7183b6424838460052e637ffd0222bee0804fd7/src/nvme.c),
it creates the I/O CQ before the SQ and supplies both T8132 base
addresses. Each submission pairs a 64-byte NVMe command with a zeroed
128-byte NVMMU slot. Hardware tags rotate over 64 slots. Nucleus loan
IDs increase independently and require a fresh queue after 65,535
data commands.

Each data command borrows one 16 KiB frame for one to four consecutive
4 KiB blocks. Short writes use a zero-padded staging page and touch
only the requested LBAs. Data, journal and checkpoint writes keep
separate FLUSH barriers. The driver checks the CQ phase and tag,
invalidates the TCB, then acknowledges the CQ head. Only a matching
DART fence releases the frame. Timeout or a controller error adds
a reset before invalidation and closes the queue.
The volume drains all six pages after the last command. RTKit returns
its buffers and retires the stream after the coprocessor stops.

Run `python3 scripts/test_ans.py` for concurrent checkpoints, readback,
phase wrap, controller faults and failed drains. [Vesper tests](../tests/ans/)
exercise the same command path with Nucleus descriptors. The model uses
one outstanding command, namespace 1 and 4 KiB logical sectors. Physical
M4 operation still needs MMIO, cache barriers and DART hardware support.

## Apple GPU address translation

The [UAT driver](uat/) builds the three 16 KiB table pages for one
G16G user context in a 32 MiB window. The [Apple UAT layout](https://github.com/AsahiLinux/m1n1/blob/e7183b6424838460052e637ffd0222bee0804fd7/proxyclient/m1n1/hw/uat.py)
pairs a private TTBR0 with a firmware TTBR1. Only the first root is
part of the grant. ASIDs 1–63 and their monotonic epochs distinguish
concurrent users and subsequent bindings.

The [scripted adapter](../scripts/uat.py) reserves independent DART
and UAT tables and checks both walks against the same physical backing.
Nine control pages stay mapped. The read-only tile page appears only
during a loan. Changing its leaf requires an ASID invalidation. Reuse
also waits for the DART drain. Invalidation failure holds the context
and its pages. Run `python3 scripts/test_uat.py` for isolation, access
permissions, root preservation and interrupted retirement.

## AGX compute channel

The [Apple graphics driver](apple_agx_dcp/) authenticates the AGX
handoff through Astral, starts the ASC and negotiates endpoints
`0x20` and `0x21` through [RTKit](#apple-coprocessor-mailbox).
One grant describes a UAT context, a compute queue, a single event
number and ten disjoint 16 KiB mappings. The first page holds queue
information and the fourth is the work command. The last holds one
tile. The board supplies the pointers, rings, stamps and event storage.
No application page may overlap the three scratch regions.

The [host adapter](../scripts/apple_agx_dcp.py) publishes one
[RunCmdQueue message](https://github.com/AsahiLinux/m1n1/blob/e7183b6424838460052e637ffd0222bee0804fd7/proxyclient/m1n1/fw/agx/channels.py)
after checking the idle command and channel pointers. An ASC
notification wakes the driver. The dedicated event bit, consumption
of the command and the matching stamp must agree before the adapter
can request an unmap. A stale stamp keeps the tile on loan. Timeouts
and malformed events require reset before drain. A missing or stale
DART fence leaves the tile and work command unavailable.

The [scripted compute peer](../scripts/agx_model.py) consumes submissions
using [UAT and DART](#apple-gpu-address-translation). It walks the
queue info, command, tile, cursor, event and stamp addresses, verifies
each ring slot, then presents a read-only tile to the assigned consumer.
Closure drops the user root and drains the stream after reset.

Run `python3 scripts/test_apple_agx_dcp.py` after
`sh scripts/vesper-source.sh`. The scripted ASC exercises 1,281
submissions, including both channel and command ring wrap. It supplies
synthetic firmware measurements and work completion. G16G command
construction, shader execution, UAT and DART programming and hardware
interrupts still need a physical board implementation.

## DCP scanout

The [disp0 driver](apple_agx_dcp/src/dcp.ves) negotiates the `0x20`
and `0x23` endpoints of an authenticated RTKit session. The board
supplies a discovered `disp0-service`, a channel and an idle pair of
4 KiB AFK rings. Each swap sends three EPIC commands on service
`0xc0` using the iBoot 13.3+ layout. The driver sets one linear
BGRA plane with matching source and destination rectangles.

An acquired reply must match the pending ring offsets, sequence,
channel, buffer addresses and lengths. A successful swap-end reply
still leaves the previous frame pinned. A separate VBlank observation
must match the plane, incarnation, serial, address and swap ID and
reach the scheduled tick. Reuse then requires a DART fence on the
retired image. On failure, the driver retains all staged frames until
reset and four drains cover the three scanout mappings and control
pages. Each session ends before its 16-bit request sequence wraps.

The [scripted peer](../scripts/dcp_model.py) independently packs and
checks the messages and reads back the latched pixels. It walks the
[DART tables](#apple-dart) for each EPIC transfer, latch and scanout.
Frame and TX pages permit device reads. The RX page accepts device
writes. The two shared ring pages carry both head and tail updates.
An old frame stays mapped until the VBlank and its own stream flush.
The adapter copies VesperGlass RGBA into display-owned, stride-padded 16 KiB
pages. Its clock advances at the requested deadline. See the
[capture command](../vesperglass/#apple-display-model) and
[tests](../scripts/test_glass_dcp.py). This profile assumes ring
setup and service discovery. It does not implement the separate IOMFB
command endpoint or measure physical display timing.

## AD102 compute channel

The [Vesper driver](nv_ad102/) accepts a fixed set of channel grants
and byte slices. Its Loom ceiling is empty. The
[host adapter](../scripts/nv_ad102.py) owns one channel, one event loop
and a single outstanding 4 KiB tile loan. Run the following checks
with the Vesper CLI and [Astral dependencies](../astral/).

~~~sh
sh scripts/vesper-source.sh
python3 scripts/test_nv_ad102.py
python3 scripts/test_astral_firmware.py
~~~

1. The adapter authenticates the three [signed firmware files](../astral/#coprocessor-firmware)
   and constructs the GSP three-level DMA page tables. It rejects
   overlapping grants. The [BAR1 adapter](../nucleus/pcie/) checks
   the resize and VT-d setup before enabling bus mastering. A board
   must confirm the domain, PASID, epoch and a locked 256 MiB WPR2
   at the top of 24 GiB VRAM.
2. A checked wire view admits a one-page non-confidential R535
   `GSP_INIT_DONE`. The [two-party protocol](../services/rendezvous/)
   orders three RM allocations. The driver checks incoming transport
   sequence numbers independently of outgoing numbers, verifies the
   page XOR and matches the reply to the exact requested object.
3. One submission publishes two eight-byte GPFIFO entries. The first
   copies a tile and releases a semaphore. The second waits on that
   value, schedules the board's preinstalled QMD and signals a second
   semaphore. The adapter supplies five contiguous GPU virtual pages
   for the push buffer, source, destination, QMD and semaphores. Only
   the tile bytes and a monotone loan ID come from the client.
4. USERD progress and both matching stamps request invalidation. A
   matching domain drain releases the loan. Failed or malformed
   completions require both reset and drain. Missing evidence keeps
   the tile pinned. Close is terminal, including after recovery.

The [scripted AD102 peer](../scripts/nv_model.py) models a single
group with 1 MiB of private VRAM. It walks the firmware tables,
checks allocation requests and reconstructs the expected push buffer
and GPFIFO entries before passing a tile to its assigned consumer.
The peer clears the staging page on every drain and the whole private
allocation on reset. It has no access to physical PCI devices.

The tests use independently encoded packets and a scripted board with
synthetic firmware. They cover ring wrap, stale replies, aliasing,
stamp and consumer errors, and lost acknowledgements. Actual PCIe
setup, FWSEC execution, address translation, QMD and shader deployment,
MMIO, interrupt delivery and display output require a hardware adapter.

The [R535 transport](https://github.com/torvalds/linux/blob/v6.14/drivers/gpu/drm/nouveau/nvkm/subdev/gsp/r535.c)
and [channel parameters](https://github.com/torvalds/linux/blob/v6.14/drivers/gpu/drm/nouveau/include/nvrm/535.113.01/common/sdk/nvidia/inc/alloc/alloc_channel.h)
define the wire layout. NVIDIA's [AD102 class list](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/main/src/nvidia/generated/g_gpu_class_list.c)
selects `0xc56f` for the channel, `0xc9c0` for compute and
[`0xc7b5`](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/main/src/common/sdk/nvidia/inc/class/clc7b5.h)
for DMA. The copy class [`0xc8b5` in §10.4](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/main/src/common/sdk/nvidia/inc/class/clc8b5.h)
is a Hopper class. The AD102 profile refuses it.

## GPU tile loans

The [typed driver](gpu/) moves a linear `VelloTileArena` into a
`TilePass` with a Nucleus queue and consumes one pinned
`DeviceDoorbell` to issue the command. The board supplies a unique
frame grant, a preinstalled mapping and an engine-specific cookie.
An unpublished failure returns the idle mapping to its caller.
The AD102 path shares its [GPFIFO encoder](nv_ad102/gpfifo/) with
the GSP driver and checks the channel object and tile IOVA before
encoding. The AGX profile uses a 16 KiB page and advances by 0x100
per stamp. Call `bind_agx` with the RTKit receipt before the first
kick. The queue domain and submission queue ID encode stream and lane
plus one. The cookie names the UAT context. The queue state stays in
the linear arena between transfers. The [AGX driver](#agx-compute-channel)
encoder and event reader handle the actual wire messages. A generic
signal cannot complete an AGX transfer.

The board reports a matching event and a separate invalidation
completion. Only the latter lets the [Nucleus waiter](../nucleus/src/escrow.ves)
resume or reap. A rejected fence returns the live pass. If reset starts
after the hardware signal, collection still waits for reset completion
and a fence. One delivery permits one reap and a 24-byte notification
cell. The tile stays in the donated frame. The typed adapter models
custody and command publication. A physical board still has to order
its cache operations and perform the MMIO write.

Run `sh scripts/test-gpu.sh` for both page sizes, stale identities, a
lost fence, duplicate publication, early flags, cancellation before
publication, malformed events, both terminal outcomes and a
compiler rejection for dropping the pending transfer.

## Block transport

The [block transport](transport/) depends on no kernel package. The
NVMe encoder sees only a command ID, IOVA, byte length and direction.
The [host adapter](src/lib.ves) and the [RV64 adapter](../nucleus/rv64/src/nvme.ves)
validate the DMA descriptor before making that projection. Only the
kernel handles the loan. The transport shares the VirtIO codecs with
the public driver API.

The [NVMe transport](transport/src/nvme.ves) drives one command at a
time. The board handles one register, queue, clock or reset request
per step. Each transaction clears five private pages, identifies namespace
one, validates the active LBA format and checks the exact queue, head,
command ID and status of each completion. A reset must finish before
the board can return a borrowed page to the kernel. RV64 exercises a
single-sector grant with force unit access. The volume protocol accepts
4 KiB requests under a separate grant and requires a second, independently
acknowledged FLUSH after a write.

The [scripted device](../tests/nvme-bus/src/lib.ves) tests damaged
completions, missing resets, timeouts and grant limits. Run
`sh scripts/test-rv64.sh` to check the hardware adapter against QEMU's
NVMe trace, including refusal of a namespace with 4 KiB logical sectors.

The [keyboard](keyboard/src/lib.ves) and [NIC](nic/src/lib.ves) share
[modern VirtIO configuration](transport/src/stream.ves). The input
profile accepts type 18 with VERSION_1. It sets up 64 eight-byte event
buffers in one 4 KiB page, checks the FIFO completion id and length,
and uses wrapping 16-bit indices. The profile assumes QEMU returns
entries in the order it took them. A key event emits at most one
printable US-layout byte, Enter, Tab, Backspace or a supported control
code. Home, End, arrows, Delete and Ctrl combinations share the
[Folio commands](../services/vesh/console/#edit-a-frame-in-folio) with serial. The
decoder clears its modifier state and discards input through the next
synchronization report after a dropped-event notification.
F12 changes the [inspection route](../nucleus/display/#f12-inspection)
on a fresh press. The adapter observes this state separately from the
character byte. A dropped event cannot restore keyboard input to the task.

`python3 scripts/test_keyboard.py` checks the complete page against an
independent layout, ring wrap, invalid completions, PCI identity and
key combinations. The regular driver suite also runs the Vesper setup
and event tests under the evaluator, JIT and native executable.

[The split queue controller](transport/src/device.ves) has no FFI
authority. A cycle consumes one reply at a time and emits a register
access, a queue word access, a clock sample, a blocking reset or a
terminal status. The [RV64 adapter](../nucleus/rv64/src/block.ves)
executes each action in the supervisor. Reads and writes accept only the
single donated frame and a separate aligned queue. The untrusted block
number cannot name either address. A writable volume requires FLUSH.
The queue may reuse a completed head to send that request only after
checking the first status byte. A reset must complete before the
loan can return, including on the timeout and failed-flush paths.

[The bus model](../tests/block-bus/) checks read and write grants,
capacity changes, read-only devices, missing features, ring state,
timeouts, completion metadata and failure of the second command. It
counts resets and notifications independently. The RV64 tests also
compare the device trace and disk contents against a QEMU controller.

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

## Foreign PHY capsule

`python3 scripts/phy.py test` links a [Vesper envelope](phy/src/lib.ves)
to a [C test provider](phy/vendor.c) for each board. The provider models a
status register block. It does not drive a physical Ethernet controller.
Use `python3 scripts/phy.py build x86_64` to save one build, substituting
`aarch64` or `riscv64` for the other boards. Output lives under
`build/phy/<arch>/`. Boot `board.bin` on x86 and `board.elf` elsewhere
with the corresponding board's QEMU command. The RV64 build uses one hart.
The image builder needs a 64-bit Linux host, Python 3 and a C linker in
addition to the [board tools](../nucleus/ports/README.md).

1. [Astral](../astral/loader/src/lib.ves) checks the static ELF and returns
   its exact executable extent. The builder copies that same buffer into
   zeroed pages. One immutable segment starts at 0x400000, with constants
   at 0x500000, private data at 0x520000 and a separate stack above the
   guard gap. The task has no other executable mapping.
2. The caller retypes and maps one donation. The Vesper package has just
   `Ffi[VendorPhy]` and imports [linear handles and mappings](phy/sys/vendor_phy.vsys).
   The task lends the C provider the first 16 bytes of the page. The view
   covers this status block without copying it. The native mapping registry
   and view header occupy fixed private storage. No provider code or allocator
   is linked into the privileged image.
3. The task validates a 1 Gbps link and checks reserved bits, invalid link
   state, a fault, failed polling, failed mapping, inconsistent duplex and
   failed open. It must then reopen successfully and unmap the donation.
4. A separate image reads the other domain during a poll. Test traces must
   identify an access fault at 0x581000 from the capsule's admitted code.

The entire capsule, including the Vesper wrapper, runs at user privilege.
The kernel discards the task on an unhandled fault. An imported C library
can affect its own task's private state, so the nucleus grants it no
authority on the strength of the task's own validation report.

## Linux XDP

`sh scripts/test-xdp.sh` builds two independent eBPF objects and checks
each with `vesper ebpf check --stack-budget 512`. This is the current
CLI's stack-bound check. The manuscript's source annotation is unavailable
on this frontend. The test requires rejection under a 32-byte budget and
of a reservation with no discard on one path.

* [Ingress](xdp/ingress.ves) is for an IPv4-only Ethernet lane. It passes
  frames shorter than the 18-byte view, passes network-order IPv4 and
  drops other EtherTypes. It reserves four bytes for an alert, discards
  the reservation for a zero EtherType and submits only a fixed code
  otherwise. No event is required for a drop.
* [Checksum](xdp/checksum.ves) is an optional fixed-header IPv4 stage.
  Ten bounded big-endian loads feed a one's-complement sum using the
  kernel's loop helper. Truncated fixed headers and checksum failures
  drop. Other shapes are left to the IP stack.

The suite extracts the actual ELF instructions, validates the single
map relocation and feeds both objects to the upstream Vesper eBPF
interpreter. It checks the packet bytes after every run and verifies
the final ring log for submit, discard and full-ring behavior. It
does not load programs into Linux or alter a host interface.

### PCI register layout

The [PCI adapter](transport/src/pci.ves) accepts a modern VirtIO block
function with four 4 KiB regions in a 64-bit BAR 4. It follows the
conventional capability list with a visited bitmap and checks lengths,
page offsets, multiplicity and the notification multiplier. The common,
interrupt, device and notification pages must occur at 0, 4096, 8192 and
12288. Queue notification uses a 16-bit write. Reading the interrupt
status clears it on PCI. The controller sees the same logical register
interface as the MMIO device. This is a fixed board contract for QEMU.

### Private VirtIO network link

The [network driver](nic/src/lib.ves) uses separate receive and
transmit queues on a modern VirtIO network function. It negotiates
VERSION_1 and MAC with all checksum and segmentation offloads disabled.
The [PCI decoder](transport/src/pci.ves) checks the device and class
independently for storage and networking. The NIC uses function
00:06.0 and a separate BAR at 0xe0010000.

Each queue owns a 4 KiB supervisor page. The descriptor table starts at
0, the available ring at 256, the used ring at 512 and the packet at
1024. There is one live descriptor per queue. The [adapter](nic/adapter.c)
resets the device before staging and again before reading payloads,
including after a timeout. The guest task only exchanges words through a
separate mailbox. Its own frame and the mailbox never appear in a
descriptor. This QEMU model trusts the emulated device to respect DMA
addresses. A physical deployment would need device isolation.

The receive path checks completion IDs, lengths, the 12-byte VirtIO
header, [wire format](broker/src/lib.ves), checksums, operation,
transaction and continuation ranges. A message carries at most 1024
payload bytes. A four-message transfer fits in one guest frame.
[Register traces](../tests/nic/) exercise both queue programs and
[host tests](../scripts/test_nic.py) compare actual DMA pages with
independently built descriptors and inject bad completions.

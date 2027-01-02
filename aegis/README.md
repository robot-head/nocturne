# Aegis

## Import a local OCI layout

Use the [Vesper binaries and matching packages](../README.md), the
[proof tools](../proofs/), Rust with the `wasm32-unknown-unknown` target,
Clang with Wasm support and llvm-ar. Tests also use the zstd CLI.
The examples assume the [Astral demo publisher](../astral/#signed-generations)
and a local OCI image layout at `demo/layout`.

~~~sh
sh scripts/test-aegis.sh
bin/astral oci-import demo/layout --arch x86_64 --ref nightly \
  --name @demo/linux --vault demo/keys --key builder > demo/linux.vpkg
bin/astral init demo/linux-store --arch x86_64 --publisher demo/builder.npb
bin/prism --store demo/linux-store astral import < demo/linux.vpkg
bin/prism --store demo/linux-store astral inspect 1
~~~

Use `rv64`, `aarch64` or `x86_64` for `--arch`. Omit `--ref` for a
single matching manifest. A tag selects within that directory. Use
`--ref sha256:…` with the complete digest to pin the input. Verify the
source independently before signing. The command checks consistency
with the local index. It cannot authenticate a registry or the origin
of an unpinned index.

The guest module has no imports. It parses tar headers and expands
plain tar, gzip or zstd from OCI v1 layers. The reactor checks the
Wasm descriptor, memory limits, fuel and compiled image binding. The
host checks descriptor sizes, both sets of SHA-256 digests, Linux
platforms and the final BLAKE3 root. It handles the OCI JSON, PAX
fields, whiteouts and canonical paths in memory. The Wasm receipt
does not establish semantic correctness of the codecs.

The resulting signed `sysroot` has a zero capability ceiling. Linux
permission bits and links are data in the `rootfs` subtree. No
symlink is created on the host. The importer removes special mode
bits and rejects devices, duplicate paths, unresolved hard links,
ambiguous platforms and paths through symlinks. It accepts regular
files, directories, links and a bounded PAX and GNU long-name subset.
The full package includes `oci.json`, the 28-byte `OciCbomWire` and
the read-only Castore tree of 4 KiB extents. The complete root is
signed independently of the short prefix in that wire record.

### Resource requests

Manifest annotations are decimal strings. Unknown Aegis annotations
fail closed. Exposed ports remain descriptive. No network or GPU
authority is issued by the importer.

| Annotation | Default | Accepted |
|---|---:|---|
| `org.nocturne.aegis.region-mib` | 256 | 16–4,096 |
| `org.nocturne.aegis.fuel` | 1,048,576 | 1–16,777,216 |
| `org.nocturne.aegis.tier` | 1 | 1 for a Linux ABI service, 2 for a VM |
| `org.nocturne.aegis.gpu` | 0 | 0 for none, 1 for an x86-64 AD102 channel, 2 for an AArch64 AGX context. A device request requires Tier 2. |

`aegis inspect` reports the signed `gpu_request` separately from granted
authority. Launch requires an explicit matching grant. The
[channel policy](gpu/) consumes one linear `GpuChannelGrant`, binds it
to the signed package and checks the epoch, domain, context, PASID or
stream ID at completion. A reset can retire an outstanding job. It
cannot return a result for that job.

The importer accepts up to 128 layers. A blob may use 16 MiB on disk
and 128 MiB expanded. The image has a 256 MiB cumulative expansion
budget and a 128 MiB final file budget. Each layer uses a fresh
Wasmtime store with up to 64 MiB memory, 16,777,216 fuel per call
and a bounded total across calls. A highly compressed layer can hit
the fuel or decoder window limit before the size limit. No registry,
daemon, kernel mount, GPU or network connection is required to import.

## Static Linux on Nocturne

The default tier runs one Linux ELF64 process on a serial Nocturne
QEMU board. It accepts static executables and [a bounded dynamic
musl profile](#dynamic-musl). Use a signed generation with an executable regular
file and a Linux entrypoint. Omit `--kernel`. For example, if the
entrypoint is the included [Linux test program](../tests/aegis-linux/),
these commands produce `hello World` followed by the input on stdout,
`done` on stderr and exit status 37.

~~~sh
printf ' from stdin\n' | bin/aegis run --store demo/linux-store 1 --stdin -- World
echo $?
~~~

Use `--arm16` on AArch64 for the 16 KiB QEMU board. The other profiles
use 4 KiB pages. The Vesper release, Zig and the selected QEMU system
emulator must be available. The launcher links a fresh board with
its [Vesper sentry](sentry/) and a fixed, stopped peer. It installs
the Linux initial stack with `argv`, environment, UID, GID and auxiliary
vector. The peer can issue `syscall`, `svc #0` or `ecall`. A
[reflected trap](../nucleus/dispatcher/#reflecting-a-peer) suspends it.
The sentry's lexical `LinuxSyscall` handler interprets the register
frame and supplies one result. The [unprivileged adapter](data/sentry.c)
passes scoped memory views and transports the result to the host.
Neither task has disk or network access.

The [ELF checker](elf/) accepts little-endian static executables fitting
the [board layout](data/linux.ld) or the [sealed distribution profile](#alpine-busybox).
The fixed layout starts code at 0x400000, constants at 0x500000 and
writable data at 0x520000. Both profiles reject interpreters, dynamic
segments, executable stacks and unsupported program headers. Loadable
bytes are copied without patching. The static profile supports threads
within a process. Neither launch path supports fork or a file tree mount.

Implemented operations cover standard descriptor reads, writes, close,
scatter/gather I/O with up to 64 iovecs, process and user IDs, break
adjustment, x86-64 FS base setup, clear-TID registration and exit.
`getcwd` returns the image working directory. `uname` reports the
Linux personality, its Aegis release and the emulated architecture.
The real, effective and saved user and group IDs are fixed. Only
requests to retain those IDs succeed through `setuid` and `setgid`.
`fcntl` can query access modes and manage `FD_CLOEXEC` and
`O_NONBLOCK` on open descriptors.
Sockets and ungranted file access are denied. Unsupported calls return ENOSYS.
Input and file grants together are at most 64 KiB and share a 120 KiB
budget with the initial stack and launch header. Each output stream holds
up to 32 KiB. Each reflected call spends one fuel unit. A fault, 128 uninterrupted guest
timer ticks, exhausted call budget or failed boot stops the run.
`--timeout` bounds the emulator. The launcher returns 125 on failure.
Tier 1 cannot fall back to a guest kernel.

Grant individual read-only files with a repeated `--file`. For example,
the following selects two regular files from the **signed image**.

~~~sh
bin/aegis run --store demo/linux-store 1 --file /etc/settings --file /data/input
~~~

Up to 16 canonical absolute paths are allowed. Aegis checks the guest UID
and GID, search permission on the parent directories and read permission
on the file. A directory, link or inaccessible file fails the launch.
The Astral pager supplies the granted bytes. `openat` accepts the exact
path or a name relative to the image working directory. Descriptors
support `read`, `readv`, `pread64`, `lseek`, `fstat` and `close`.
The static profile reserves descriptors 0–2 for the three streams.

### Alpine BusyBox

With Alpine 3.22 `busybox-static` 1.37.0-r24 installed as a regular
`/bin/busybox` in a signed Tier 1 image, run individual applets on the
Nocturne board. The same commands work for all three architectures.

~~~sh
bin/aegis run --store demo/linux-store 1 --entrypoint /bin/busybox -- echo evening
printf 'zeta\nalpha\nbeta\n' | bin/aegis run --store demo/linux-store 1 --entrypoint /bin/busybox --stdin -- sort
bin/aegis run --store demo/linux-store 1 --entrypoint /bin/busybox --file /etc/passwd -- cat /etc/passwd
~~~

The checker requires an ELF header in the first load, one audited RX
extent, and a final RW segment beginning with a page-sealable GNU RELRO
prefix. Code and data cannot share a board page. Seal pages are read-only
from the first instruction. The program must fit below 0x540000 on
the normal boards or in 0x10000–0x13ffff for low RV64 executables.
The [mapping descriptor](../nucleus/dispatcher/#on-the-boards) keeps
guards, the mmap arena and stack at fixed offsets from the slot base.
All missing bytes inside the mapped read-only range are zero.

To repeat the distribution check, put the unmodified executables in
`x86_64.busybox`, `aarch64.busybox` and `riscv64.busybox` under one
directory and set `AEGIS_BUSYBOX_ROOT` to its path. Run
`python3 scripts/test_aegis_busybox.py` after the Aegis build. It uses
local files only and exercises an imported, signed image in QEMU,
including 16 KiB Arm. The default suite builds a separate
[fixture](../tests/aegis-linux/static.ld) and checks that a store into
the sealed range traps. Other BusyBox versions or applets can require
additional calls or a different layout. A binary that fails Astral's
instruction audit cannot enter this profile.

### Dynamic musl

Tier 1 can also run an unmodified ELF64 position-independent executable
with a musl interpreter. Install both as executable regular files in
the same signed Tier 1 generation. The only accepted interpreter path is
`/lib/ld-musl-ARCH.so.1` with `ARCH` set to `x86_64`, `aarch64` or
`riscv64`. The loader supplies the program's sole dependency,
`libc.musl-ARCH.so.1`. Both names are checked in Vesper. The launcher
does not consult the workstation's library paths.

For example, with Alpine 3.22 sed 4.9-r2 and musl 1.2.5-r14 in the image,
this command prints `evening star`.

~~~sh
printf 'evening sky\n' | bin/aegis run --store demo/linux-store 1 \
  --entrypoint /bin/sed --stdin -- 's/sky/star/'
~~~

The [ELF checker](elf/src/lib.ves) admits two ET_DYN files with
disjoint, page-aligned permission boundaries. The interpreter has
1 MiB at `0x400000`. The program has 256 KiB at `0x500000`, including
its zero-fill area. Both must fit the [board descriptor](../nucleus/dispatcher/#on-the-boards)
and pass Astral's code audit. The first load of each contains its ELF
headers, and there is one RX range and one final writable segment.
Each dynamic table must lie inside the GNU RELRO prefix. Other library
dependencies, text relocations, search paths and executable stacks
are rejected. Neither executable file becomes a guest file grant.

The peer starts at the interpreter. The initial stack carries the
interpreter base in `AT_BASE` and the program's header table and entry
point in `AT_PHDR` and `AT_ENTRY`. Relocation runs as ordinary user code.
The loader may use `mprotect(PROT_READ)` on either exact RELRO range.
The Nucleus removes write permission from the peer's pages. The sentry
also refuses syscall writes through its aliases. The transition cannot
be reversed, and neither image can obtain new executable pages.

The standard [ELF tests](../scripts/test_aegis_elf.py) generate a
two-image fixture, check malformed headers, exit from the second RX
range and fault on stores to either sealed prefix. To repeat the stock
distribution tests, place the original interpreter as `musl` and the
two Alpine executables as `tree` (2.2.1-r0) and `sed` under each of
`x86_64/`, `aarch64/` and `riscv64/`. Run after the Aegis build.

~~~sh
AEGIS_DYNAMIC_ROOT=/path/to/files python3 scripts/test_aegis_dynamic.py
~~~

This test imports and signs the files, runs both programs, checks
read-only file access and replays a sed invocation with Chronicle.
It exercises both Arm page sizes. Other binaries may exceed the
payload, heap or private mapping budget or require unsupported calls.
For glibc's runtime linker and arbitrary shared-library sets use Tier 2.

### Threads and I/O

`clone` and `clone3` can create up to three additional threads in the same address
space. They share the descriptor table, working directory, clock and
fuel budget. The [scheduler](sentry/src/threads.ves) assigns increasing
TIDs and rotates runnable threads after each reflected syscall. The child
starts first. `sched_yield` offers an explicit scheduling point. Timer
interrupts enforce the per-entry limit. A tight loop can still exhaust
that limit and terminate the whole process.

The [dispatcher](../nucleus/dispatcher/#reflecting-a-peer) holds each
thread's continuation while it is stopped. `CLONE_SETTLS`,
`CLONE_PARENT_SETTID`, `CLONE_CHILD_SETTID`, `CLONE_CHILD_CLEARTID`
and `set_tid_address` support startup and joining. The sentry checks the
stack and TID destinations before starting a child. On `exit` it clears
the thread's registered word if still writable, wakes a waiter and
retires the bank. The last exit or `exit_group` ends the process.
The 64, 80 and 88 byte `clone_args` layouts require a writable stack
range and no pidfd, signal on exit, cgroup or namespace request.
`rt_sigprocmask` reads or updates a thread's 64-bit mask. Child threads
inherit a copy. SIGSTOP and SIGKILL stay unblocked. There is no parallel
execution or signal delivery.

Up to four `pipe2` queues share the same 16 descriptor slots as files.
Each holds 8 KiB. `read`, `write`, `readv` and `writev` use private
buffers in the sentry. Small writes (up to 4096 bytes) require room for
the full request. Closing a writer lets its reader drain the queue
before EOF. Writing to a closed reader returns EPIPE. A pipe operation
that would block returns EAGAIN even without `O_NONBLOCK`.

`epoll_create1`, `epoll_ctl` and `epoll_pwait` support 32 registrations
across pipes and the completion ring. x86-64 also accepts `epoll_create` and
`epoll_wait`. A wait checks the queues in rotation and reports data,
space, hangup and error. A one-shot registration needs an explicit
`EPOLL_CTL_MOD` to rearm. Close retires a descriptor's registrations
before reuse. The sentry rejects edge-triggered events, nested epoll
sets and signal masks. `ppoll` and x86-64 `poll` accept up to 64
entries, including streams, files and epoll descriptors. A finite wait
with no ready events advances the private clock by the timeout and
returns zero. An indefinite wait in that state returns EAGAIN.

One [`io_uring`](sentry/src/uring.ves) descriptor supports up to 32
submissions and 64 completions. Use `io_uring_setup` with default flags,
`CQSIZE` or `CLAMP`, then map the combined SQ/CQ page and the SQE page
with `MAP_SHARED`. The returned offsets follow the Linux 64-byte SQE,
16-byte CQE ABI. `IORING_REGISTER_PROBE` reports NOP, READ, WRITE,
READV and WRITEV. Reads from granted files accept a byte offset or
−1 for the file's current position. Pipes and streams accept 0 or −1.

`io_uring_enter` processes a batch synchronously while the peer is
stopped. The sentry checks the private cursors, snapshots all selected
SQEs, then executes each through the regular descriptor and buffer
checks. A full completion queue applies backpressure. An empty wait
with no work returns EAGAIN. Poll and epoll report completions and
available space. Unmapping either control page disables the ring until
close. The guest cannot redirect a syscall's writes into live queue
metadata. There is no host ring, asynchronous DMA, SQPOLL, linked
submission or registered buffer support in this profile.

The Linux clock starts at zero. Each reflected call adds a microsecond
of virtual time. `clock_gettime`, `clock_getres` and `gettimeofday`
expose this deterministic timebase, with nanosecond resolution and no
host wall time. `nanosleep` and `clock_nanosleep` advance it without
blocking the host. `futex` checks the value before parking a thread.
Wake matches the address, private flag and bitset, then returns the
number of threads released. When all threads are waiting, virtual time
advances to the earliest deadline. Expired waits return ETIMEDOUT.
A mismatch or a wait cycle without a possible waker returns EAGAIN.
Futexes are local to the address space.

`mmap`, `mprotect` and `munmap` use a 256 KiB private arena. A
`MAP_PRIVATE` mapping can start zeroed (`MAP_ANONYMOUS`) or copy pages
from a granted file. Both support `MAP_FIXED` and `MAP_FIXED_NOREPLACE`
inside the arena. The sentry rounds lengths up to the board page size,
clears reused memory and zero-fills the last partial file page. Mapping
whole pages past EOF is rejected. Fixed addresses and file offsets must
be page-aligned, including on the 16 KiB Arm profile. Both guest loads
and stores and syscall buffers obey the current permissions (none, read
or read/write). Executable mappings are denied.

`sh scripts/test-aegis.sh` builds a signed image for each architecture.
With the corresponding QEMU user emulator installed it checks the same
ELF under the Linux ABI as well. Tests cover binary I/O, credentials,
permission denials, malformed headers, guest faults and the Arm page sizes.

### Recording a Linux run

Use `--record` on a Tier 1 launch to save up to 4096 reflected calls as
an [Atelier Chronicle](../atelier/). The launcher reports a BLAKE3
root and call count on stderr. Keep that root separately and assign
its 64 hex digits to `root` for the next commands.

~~~sh
bin/aegis run --store demo/linux-store 1 --record run.ncr -- World
bin/atelier chronicle aegis/sentry/src/lib.ves run.ncr --root "$root" --tick 2
bin/aegis run --store demo/linux-store 1 --replay run.ncr --root "$root" -- World
~~~

The first event binds the signed package and launch bytes, including
arguments, input, file grants and page size. Each subsequent call
records the Linux number and six argument registers, the result and the
virtual clock. The final event covers status, stream sizes and a digest
of both streams. Starting at the first successful clone the record
also covers the issuing TID, next TID, scheduling state and actual
resume value. Replay checks the root and source, boots a new guest
with the same stack seed and compares every effect. A mismatch stops
publication of the guest's output and reports the first differing tick.
Replay still requires the original inputs and a trusted Astral store.
Log entries cannot grant file access.

Treat recordings as private debugging data. They contain guest register
values and the guest's `AT_RANDOM` bytes. Save them in a protected
directory. The launcher creates a new mode-0600 file and refuses to
replace an existing path. This comparison covers syscall boundaries
and outputs. It does not snapshot guest memory or instruction timing.

### Static musl check

The [libc example](../tests/aegis-linux/musl.c) uses `fgets`, `fputs`
and initialized thread-local data. The optional test links the platform's
unmodified musl startup objects and static library using the board linker
script. It signs and imports each ELF, runs it on Nocturne and checks
both streams and status 29. With Debian 13 `musl-dev` packages extracted
under `$AEGIS_MUSL_ROOT/{amd64,arm64,riscv64}/usr`, run the following
after building the unpacker.

~~~sh
AEGIS_MUSL_ROOT=/path/to/extracted/packages python3 scripts/test_aegis_musl.py
~~~

The [pthread example](../tests/aegis-linux/threads.c) creates and joins
three children in succession. It checks TLS, mutexes, a condition
variable and a yielded continuation. The tests use QEMU user mode
as an additional Linux reference when available. The default tests
require only the system emulators.

To exercise the [liburing example](../tests/aegis-linux/liburing.c),
also extract Debian 13 `liburing-dev` 2.9 for all three targets and
`libgcc-14-dev` for riscv64 into the corresponding architecture
directories. The RISC-V library needs the `__clzdi2` runtime helper.
The test probes available operations, reads a file grant with
positional vectors, submits NOPs, writes to stdout and wraps both
queues. It also runs on the 16 KiB Arm profile.

~~~sh
export AEGIS_MUSL_ROOT=/path/to/extracted/packages
AEGIS_URING_ROOT="$AEGIS_MUSL_ROOT" python3 scripts/test_aegis_musl.py Musl.test_liburing
~~~

## Running Linux under QEMU

Use a layout with `org.nocturne.aegis.tier` set to `"2"` in the
selected manifest's **annotations**. Sign and import the layout as
above. Give Aegis a trusted, local Linux kernel of the matching ISA
with initramfs, serial console, tmpfs and memfd support built in.
Debian 13 Linux 6.12.117 and static BusyBox 1.37 work on these boards.

| Store architecture | Kernel file | QEMU system emulator | Machine |
|---|---|---|---|
| `x86_64` | x86 bzImage | `qemu-system-x86_64` | q35 |
| `aarch64` | uncompressed Arm64 Image | `qemu-system-aarch64` | virt |
| `rv64` | uncompressed RISC-V Image | `qemu-system-riscv64` with OpenSBI | virt |

~~~sh
bin/aegis inspect --store demo/linux-store 1
bin/aegis read --store demo/linux-store 1 bin/busybox --size 20 | od -tx1
bin/aegis run --store demo/linux-store 1 --kernel demo/bzImage
printf 'from stdin\n' | bin/aegis run --store demo/linux-store 1 \
  --kernel demo/bzImage --entrypoint /bin/busybox --stdin -- cat
~~~

Replace `1` with a complete package root to pin a generation.
`read` faults regular file ranges through the Astral pager. It never
follows guest links. The VM command checks the full signed root,
platform, canonical metadata, file modes and resource requests again.
By default, it runs the OCI entrypoint and command. Arguments after
`--` replace Cmd. `--entrypoint` replaces the executable and clears
the default Cmd. No command
passes through a host shell.

[Crucible-Linux](../atelier/linux/) can additionally bind the build
to a project and kernel lock, and publish edits to an Oxbow directory.

PID 1 is a small static guest adapter built with Zig 0.14.1. The
launcher constructs a new initramfs in a private temporary directory.
It maps no host directory, disk, NIC or GPU. The guest sees the
read-only image, four character devices, a disposable 16 MiB tmpfs
at `/tmp` and the OCI environment. PATH has a guest-only default.
Guest UID and GID zero map to 65534. A numeric user defaults to its
matching GID. Named users and groups use regular files in the image.
PID 1 removes supplemental groups and sets no-new-privileges.

The default caller ceiling is 512 MiB and 4,194,304 fuel units.
Use `--max-memory` and `--max-fuel` to change it. Aegis uses the
requested guest RAM and maps each started 1,048,576 fuel units to a
second of Linux process CPU time. `--timeout` bounds total emulator
wall time between zero and 300 seconds, default 45. Input is empty
unless `--stdin` is set. Each stream is bounded at 1 MiB and buffered
until exit. Pipes carry raw bytes. TTY output goes through Conduit.
The CLI returns the guest status, 128 plus the signal for a terminated
process, or 125 for a launcher failure.

This is a hosted TCG path. It uses an eager copy for VM boot and
relies on the chosen guest kernel, QEMU and the host for confinement.
The CPU limit is per process. It does not establish deterministic
instruction counts or hardware isolation. Tier 1 packages cannot
silently opt into this backend.

### Compute channels in Linux

Direct QEMU can attach one compute channel to a Tier 2 process. The
[scripted AD102](../drivers/#ad102-compute-channel) and
[AGX](../drivers/#agx-compute-channel) boards handle command submission,
completion and memory ownership. A fresh [Vulkan compute process](../vesperglass/#compute-tiles)
executes two fixed kernels. The host can use Mesa lavapipe. This
interface does not implement CUDA, guest Vulkan, GPU passthrough,
physical GSP or G16G shader execution.

Build the Vulkan port with `sh scripts/build-vello.sh`. Use a Linux
kernel with VirtIO PCI, VirtIO console and devtmpfs built in. Import an
OCI layout with the matching Tier 2 and GPU annotations above and a
separate [firmware package](../astral/#coprocessor-firmware) into the
same store. Pass its full 64-character package root. On Apple provide
the independently measured handoff directory too.

~~~sh
bin/aegis run --store "$STORE" --kernel "$KERNEL" --gpu-model ad102 \
  --gpu-firmware "$FIRMWARE_ROOT" "$IMAGE"

bin/aegis run --store "$STORE" --kernel "$KERNEL" --gpu-model agx \
  --gpu-firmware "$FIRMWARE_ROOT" --gpu-handoff "$HANDOFF" "$IMAGE"
~~~

The [example client](examples/gpu.c) takes its device name from
`NOCTURNE_GPU`. Descriptor 4 (`NOCTURNE_GPU_FD`) is a private,
bidirectional VirtIO port. Both environment variables are reserved.
The client can use Wayland descriptor 3 independently. Send one
[`NGP1` request](../vesperglass/#compute-tiles) at a time. Read a
16-byte acknowledgement containing `NGR1`, the sequence, device
stamp and output size in bytes, followed by that many result bytes.
All three integers are little-endian u32. Reads and writes may be short.

The default compute timeout is 120 seconds, or 300 with Wayland.
The driver rounds each payload up to 16 bytes and zeroes its padding.
The input limit is 4 KiB per AD102 request or 16 KiB for AGX. Each
channel has a 1 MiB private working set, a maximum of 1,024 commands
and a cumulative input ceiling of 4 MiB. A scan consumes N units of
compute fuel and matrix multiplication consumes N³, starting from the
signed fuel budget. Results are returned only after the completion
stamp and mapping drain. A malformed request ends the launch.

Run `python3 scripts/test_aegis_gpu.py` after the build for both
signed paths with synthetic firmware. Set `AEGIS_ARCH` to `x86_64`
or `aarch64` and `AEGIS_KERNEL` to a matching kernel to boot the
client. The expected output is the offsets `0 3 7 9 17` and the
matrix product `19 22 43 50`.

### Capture a Linux Wayland window

Use a Tier 2 package containing a Wayland client and its libraries.
Build [Vello](../vesperglass/) and choose an output path that does
not already exist.

~~~sh
sh scripts/build-vello.sh
bin/aegis run --store demo/linux-store 1 --kernel demo/bzImage \
  --entrypoint /usr/bin/weston-simple-shm --wayland-png weston.png
~~~

With this option the guest gets a connected UNIX socket on descriptor 3.
An isolated guest process handles the xdg-shell handshake, copies the
first committed shared-memory frame, releases the buffer and requests
window close. After successful exit, VesperGlass validates the frame and
adds the Linux provenance border. A missing frame fails the run. The
guest cannot choose the output path. Existing files are never replaced.

To capture a later frame in direct QEMU, add `--wayland-frame 12`.
This selects a private VirtIO port, acknowledges each frame to the
client and saves only the requested frame. Choose 1 through 240 and
use a client that requests frame callbacks. See the
[kernel requirements](wayland/#streaming-in-direct-qemu). Stage 2
supports the default first-frame capture over the guest console.

This [WaylandBridge](wayland/) profile supports one window. A private
16 MiB tmpfs at `/dev/shm` supports POSIX shared memory. Captures
provide no input seat, clipboard, host display connection, GPU or DMA
access. A [live desktop](../vesperglass/#presenting-a-linux-window)
can grant focused input. For this profile UID 65533 is reserved and the
per-file limit is 4 MiB. Each console stream still has a 1 MiB limit.
Capture raises the default host timeout to 300 seconds. Large frames
can still time out over a slow emulated serial port. On RV64 stage 2,
QEMU uses a virtual clock at eight nanoseconds per instruction and
advances to the next timer when idle so the UART can drain.

### Running Linux under Nocturne stage 2

Add `--stage2` to give a signed Tier 2 image a private physical memory
range under the [Nocturne monitor](../nucleus/hv/). Each example needs a
store containing the matching BusyBox and a local Linux kernel.

~~~sh
bin/aegis run --stage2 --store demo/arm-store 1 --kernel demo/Image \
  --entrypoint /bin/busybox --timeout 120 -- uname -m
bin/aegis run --stage2 --store demo/rv-store 1 --kernel demo/vmlinux-riscv64 \
  --entrypoint /bin/busybox --timeout 120 -- uname -m
bin/aegis run --stage2 --store demo/pc-store 1 --kernel demo/bzImage \
  --entrypoint /bin/busybox -- uname -m
~~~

This option builds the monitor with Vesper and Zig. It requires
64–512 MiB of guest RAM in multiples of 32 MiB. The emulator reserves
an additional 32 MiB for Nocturne. The default
Tier 2 command still boots Linux directly. A failed monitor launch exits
with an error and never retries the direct path.

On Arm the monitor selects VHE and a 16 KiB second-stage granule. The guest can
use 4 KiB pages. Its device tree names only the boot CPU, memory, timer,
GICv3, PL011 and PSCI. On RV64, Nocturne provides the M-mode startup,
SBI calls, a virtual timer and polled UART. The guest runs in VS mode
with Sv48x4 translation and needs a supervisor Image with a 2 MiB load
offset. The stage-2 path requires the H and Sstc extensions in QEMU.

On x86-64 install Bochs 3 with the term plugin. Debian 13 packages are
`bochs bochs-term bochsbios vgabios`. This profile runs a 64-bit bzImage
inside VMX with EPT and VPID. A private staging disk supplies the kernel
and initrd to the loader. The guest has no access to that disk. A boot
can take several minutes. The default timeout for Bochs is 300 seconds.
Set `BOCHS` to the path of `bochs-bin` to select the executable and enable
the VMX tests. The regular QEMU console images require no Bochs install.

A guest fault stops the VM. The launcher accepts
the PID 1 result only after the monitor has retired its mappings. The
serial result still depends on a trusted kernel. These single-CPU
profiles have no hardware AIC, virtual block or network devices, or live
migration. `python3 scripts/test_stage2.py` exercises the monitor with a
small program at the guest privilege level on each board without a
guest distribution.

To reproduce the boot check with your own matching kernel and static
BusyBox binary, run the following from the repository root. Without
these variables the suite runs the portable checks and skips Linux boot.

~~~sh
AEGIS_ARCH=x86_64 AEGIS_BUSYBOX=demo/busybox AEGIS_KERNEL=demo/bzImage \
  sh scripts/test-aegis.sh
~~~

# WaylandBridge

The [Vesper request handler](src/protocol.ves) accepts complete
little-endian Wayland requests for one client. It supports a single
xdg-shell toplevel, scale one, and shared memory with ARGB8888 or
XRGB8888 pixels. A connection starts with 1024 zero words. Objects
use client IDs 1–127 and up to 64 server selection IDs. The handler processes at most 4096
messages of at most 4096 bytes. Unsupported methods end the session.
Captures and ordinary windows advertise no seat. No profile grants
a connection to the host display, GPU or network.

The handler returns one operation per message. The caller executes
the operation before submitting another message and terminates on any
error. The first reply word is the request object.

| Code | Operation | Remaining reply words |
|---|---|---|
| 0 | Terminate the connection | None |
| 1 | Accepted without an event | None |
| 2 | Complete a display sync and delete its callback | Callback ID |
| 3 | Advertise compositor v4, shm v1, xdg_wm_base v2 and any granted input interfaces | Registry ID |
| 4 | Advertise ARGB8888 and XRGB8888 | Shared memory object ID |
| 5 | Import one regular file descriptor | Pool ID and byte size |
| 6 | Duplicate a pool lease for a buffer | Buffer ID |
| 7 | Close any resource and delete its ID | None |
| 8 | Configure the toplevel and xdg_surface | xdg_surface ID and toplevel ID |
| 9 | Present and release the attached buffer | Buffer, offset, width, height, stride, format, toplevel and optional callback |
| 10 | Advertise keyboard and pointer capabilities, and a name since v2 | Seat ID and version |
| 11 | Send the XKB keymap and disable client repeats since v4 | Keyboard ID and version |
| 12 | Spend a text offer on a guest pipe | Byte count |
| 13 | Close a stale receive pipe without writing | None |
| 14 | Forget an unspent text offer | None |

The [surface validator](src/lib.ves) checks a 32-byte
`WaylandFlatlandSurfaceWire` followed by exactly one tightly packed
pixel array of at most 4 MiB. A shared memory packet must leave the
IOVA, tint and reserved fields zero. Glass selects the Linux accent.
It reserves eight pixels along each outer edge and a forty-pixel title
area. A linear VesperGlass view pair joins the Linux-owned layer to its
host and prevents application content from covering that area.

Run `python3 scripts/test_wayland_bridge.py` for the native protocol
and frame tests. The Vesper replay is part of `scripts/test-aegis.sh`.

## Guest transport

Only [an explicit display request](../#capture-a-linux-wayland-window)
links [the transport](../data/wayland.zig) and the Vesper decoder
into the guest. PID 1 creates a private socket pair and retains a
separate output memfd. The server runs under UID 65533 in an empty
root containing at most a read-only keymap. It has no console, project
descriptors or new privileges. The app
gets only its standard streams and the socket. The server receives
ordered `SCM_RIGHTS` leases, checks the regular file and pool bounds
and uses positional reads to reject a short buffer. It never maps
client memory. The serial record has an explicit length and follows
the two standard streams and any workspace result.

For an end-to-end test use a Debian 13 sysroot with Weston 14,
libwayland-client, libffi8 and glibc, plus a matching Linux kernel.
The test reads exactly the client, its ELF interpreter and the three
libraries. It signs a temporary image and runs the unmodified client.

~~~sh
AEGIS_ARCH=aarch64 AEGIS_KERNEL=/path/to/Image \
  AEGIS_WESTON=/path/to/arm64/root python3 scripts/test_wayland_linux.py
~~~

The same test supports `rv64` and `x86_64`. Set `AEGIS_STAGE2=1` to
run under [Nocturne's guest monitor](../../nucleus/hv/).

## Streaming in direct QEMU

The direct QEMU test also presents 60 frames, checks for pixel changes,
then closes the toplevel and verifies the last frame. Its signed fixture
requests four seconds of guest CPU time. The application and bridge
have separate CPU limits. A large frame count may exhaust either one.

`--wayland-frame N` enables one VirtIO serial PCI device with a single
named port. The guest needs built-in PCI, VirtIO PCI, VirtIO console
and devtmpfs support. The Debian 13 kernels used by the tests have
these options. The stage-2 monitors do not grant this device.

PID 1 opens the port before launching the unprivileged bridge. The
application has no device node or descriptor for it. Its Wayland socket
remains local to the guest. A private socket pair connects QEMU to the
host with no listener. A frame starts with a little-endian 32-bit
length followed by the same surface packet used for still captures.
The port admits one complete frame at a time. The compositor validates
the packet and the surface ID, then replies with two little-endian
32-bit words. The first requests close (0) or another frame (1).
The second is a millisecond timestamp for the Wayland frame callback.
The bridge releases the buffer after the reply. It recycles the
callback ID before processing the next request.

## Focused input

The [live desktop](../../vesperglass/#presenting-a-linux-window) can
explicitly enable a separate bridge build with `--linux-input`.
It sets connection word 8 before the registry request, adding
`wl_seat` v6 and `wl_data_device_manager` v3. Clients can bind one data
device. Guest cursor requests leave the
compositor pointer intact.

The private port accepts a 16-byte little-endian `SeatWire` containing
four 32-bit words. The first two are a command and a millisecond clock.
Input commands never acknowledge a frame.

| Command | Third word | Fourth word |
|---|---|---|
| 2 | Focus, 0 or 1 | 0 |
| 3 | Surface x | Surface y |
| 4 | Left button, 272 | Released (0) or pressed (1) |
| 5 | Vertical axis, 0 | Signed distance, −100 to 100 excluding 0 |
| 6 | Linux key code | Shift (bit 0) and Control (bit 2) |
| 7 | Pointer leave, 0 | 0 |
| 8 | Approved UTF-8 byte count, 1–4096 | 0 |

The [host seat](../../scripts/wayland_seat.py) coalesces adjacent
motions and drops queued events on focus loss or overflow. The guest
checks connection ownership, committed dimensions and focus before
dispatch. Leave releases a held button. A keystroke sends the modifiers,
press and release, then clears the modifiers.

For an unmodified client test, set `AEGIS_WEV` to a matching Debian 13
sysroot containing wev 1.0.0, libxkbcommon0 and the Wayland libraries.
Run the command above with that variable and without `AEGIS_STAGE2`.
The test checks the keymap, focus, text, pointer, wheel and shutdown
through the client's own event log.

## One-use selection

Command 8 is followed by the exact approved bytes. It is produced only
by the compositor after [a physical X-Ray transfer](../../vesperglass/#transferring-a-selection).
The client needs a bound data device when focus returns. The bridge
advertises `text/plain;charset=utf-8` on a fresh server object. It never
opens a host clipboard or gives the guest a host pipe. No selection is
sent back to the host.

Only the latest offer can be read. Its first `wl_data_offer.receive`
spends the grant in Vesper before the transport writes at most one
Linux `PIPE_BUF` to a guest-supplied, write-only pipe. An old or spent
offer returns EOF. A change of focus, release of the data device, or
destruction of the offer discards unspent bytes. IDs start at
`0xff000000` and are never reused. A 65th selection ends the session.
The native transport tests exercise a full 4096-byte transfer, stale
receives, revocation and rejection of a regular file as a destination.

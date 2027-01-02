# WaylandBridge

The [Vesper request handler](src/protocol.ves) accepts complete
little-endian Wayland requests for one client. It supports a single
xdg-shell toplevel, scale one, and shared memory with ARGB8888 or
XRGB8888 pixels. A connection starts with 1024 zero words. Objects
have connection-local IDs 1–127. The handler processes at most 4096
messages of at most 4096 bytes. Unsupported methods end the session.
No Wayland clipboard, input seat, GPU handle or network is advertised.

The handler returns one operation per message. The caller executes
the operation before submitting another message and terminates on any
error. The first reply word is the request object.

| Code | Operation | Remaining reply words |
|---|---|---|
| 0 | Terminate the connection | None |
| 1 | Accepted without an event | None |
| 2 | Complete a display sync and delete its callback | Callback ID |
| 3 | Advertise compositor v4, shm v1, xdg_wm_base v1 | Registry ID |
| 4 | Advertise ARGB8888 and XRGB8888 | Shared memory object ID |
| 5 | Import one regular file descriptor | Pool ID and byte size |
| 6 | Duplicate a pool lease for a buffer | Buffer ID |
| 7 | Close any resource and delete its ID | None |
| 8 | Configure the toplevel and xdg_surface | xdg_surface ID and toplevel ID |
| 9 | Present and release the attached buffer | Buffer, offset, width, height, stride, format, toplevel and optional callback |

The [surface validator](src/lib.ves) checks a 32-byte
`WaylandFlatlandSurfaceWire` followed by exactly one tightly packed
pixel array of at most 4 MiB. A shared memory packet must leave the
IOVA, tint and reserved fields zero. Glass selects the Linux accent.
It reserves eight pixels along each outer edge and a forty-pixel title
area. A linear VesperGlass view pair joins the Linux-owned layer to its
host and prevents application content from covering that area.

Run `python3 scripts/test_wayland_bridge.py` for the native protocol
and frame tests. The Vesper replay is part of `scripts/test-aegis.sh`.

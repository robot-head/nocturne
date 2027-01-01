# Point-to-point guest broker

[The codec](src/lib.ves) implements an Ethernet/IPv4/UDP envelope with
a 64-byte total header. It accepts only one pair of addresses on an
isolated link. Documentation addresses 192.0.2.1 and 192.0.2.2 use
ports 62001 and 62002. Each direction has a fixed MAC address. The
codec checks both checksums, exact length, direction, transaction,
fragment range, reserved fields and the constraints on each operation.
Each broker datagram fits in one MTU. IP fragmentation is disabled.

The first 42 bytes are standard headers. The next 22 bytes, in network
byte order, hold the following fields.

| Bytes | Meaning |
| --- | --- |
| 42–45 | ASCII NBR1 |
| 46–49 | Nonzero transaction number |
| 50 | 1 inspect, 2 GET, 3 continue |
| 51 | 0 request, 1 success, 2 denied, 3 too large, 4 unavailable |
| 52–53 | Body length, at most 1024 |
| 54–55 | Offset in the response |
| 56–57 | Total response length, at most 4096 |
| 58–63 | Zero |

The [host adapter](../../scripts/guest_network.py) serves one connected
Unix socket per QEMU process. It opens no network listener and installs
no IP forwarding path. The grant is a single exact origin accepted by
[Lumen](../../lumen/). Each new request consumes a monotonically increasing
number before initiating a GET. No guest-provided headers, credentials,
methods or request bodies reach the HTTP transport. Continuations consume
the next fragment of that one response. The host checks the transaction,
total and offset again before sending any data. Frame checksums detect
corruption. The private inherited endpoint provides the connection's
identity.

Run `python3 scripts/test_broker_wire.py` for independent byte fixtures.
`python3 scripts/test_guest_network.py` exercises the real HTTP broker and
Chorus projection against a temporary loopback service. It uses the
[Lumen dependencies](../../lumen/).

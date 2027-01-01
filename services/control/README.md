# Conduit control

The [control lane](src/lib.ves) uses the pinned `@vesper/chorus` library.
Each transaction projects a global protocol onto GlassTerm, VeshHost and
StageWorker. The transport is Chorus MemoryNet. Four typed messages
deliver the request and its acknowledgement. No data ring space is
required. The caller installs a transition only on a matching receipt,
three closed endpoints and no faults, leaks or undelivered messages.

Each request and receipt is a u64. Bits 40–63 hold a request counter,
starting at one. Replays, skipped numbers and wrap fail. The caller
supplies the current state from its own session and a nonzero channel.
Bits 32–39 hold the request code or the resulting state flag. The
remaining bits carry the request argument or acknowledged geometry.
A viewport packs columns in the low 16 bits and rows in the high 16.
Each dimension ranges from 1 to 8192.

| Request | Argument | Result |
| --- | --- | --- |
| 1 resize | viewport | preserve paused or running |
| 2 secure attention | 0 | stopped, including during a prompt |
| 3 suspend | 0 | paused |
| 4 resume | 0 | running |
| 5 prompt | 0 | pending |
| 6 accept or 7 decline | exact prompt number | one decision |
| 8 close | 0 | closed |

A decision acknowledges a prompt. The owner must separately supply the
corresponding grant. This protocol carries no capability objects.

The [Linux worker](../conduit/#separate-producer-and-terminal-processes)
replays these transitions at both ends of its own control socket. The
worker checks the sequence and applies job control before responding.

Run `sh scripts/test-control.sh` to check both packages, replay the
exchange, explore asynchronous interleavings, and reject a discarded
endpoint. Vesper's current lint report excludes trait methods. The test
requires exact source spans for every such method, then rechecks copies
as ordinary functions in the complete package. All other exclusions
fail the test.

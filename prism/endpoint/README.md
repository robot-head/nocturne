# Literal search endpoint

The [worker protocol](src/lib.ves) uses one 63-bit word per request and
one word per reply. The [dispatcher](../../nucleus/dispatcher/) supplies
the delivery bit separately. The high seven bits hold a kind. The low
56 bits carry an unsigned integer or seven bytes in little-endian order.

| Request | Payload | Response |
| --- | --- | --- |
| `OPEN` | Text length shifted left by eight, OR pattern length | `ACK` |
| `DATA` | Text then pattern, with zero padding only at the very end | `ACK` with cumulative byte count |
| `FINISH` | Zero | `HITS` with number of matches |
| `READ` | Index of the next unread match | `OFFSETS` with up to seven zero-based byte offsets |

An open replaces any pending search. Text and pattern are each at most
160 bytes. Empty text is valid and the pattern must contain at least
one byte. The receiver knows the exact number of data bytes and offsets
before receiving them, so a zero byte and a match at offset zero remain
unambiguous. Neither task passes a pointer.

`REJECT` ends the request on malformed data, nonzero padding, premature
completion or a repeated or skipped result page. A zero count or the last
read also resets the state. [Replays](../../tests/prism-endpoint/) cover
interrupting a partial request, embedded NULs, overlapping hits, both
maximum lengths, and retrieving all 160 offsets in order.

## Streaming one frame

`STREAM` takes the same length fields as `OPEN`, with up to 4096 text
bytes. The client sends the pattern first, then the live text. Both can
share a single `DATA` word. The service builds KMP prefix links when
the pattern is complete. It keeps only the pattern, prefix links, match
state and counters as it consumes the rest of the stream.

A `MASK` reply carries the cumulative byte count in bits 0–15 and seven
match bits at 16–22. Bit *i* marks a match ending at byte *i* of this
packet. A match may begin in an earlier packet. The client subtracts
the pattern prefix and the pattern width to recover the start position.
For example, the pattern `aba` and text `ababa` travel in two packets.
The first ends a match at index 5, and the second ends one at index 0.
Their text offsets are 0 and 2.

`FINISH` returns the total match count and clears the request. No
`READ` follows a streaming request. The tests check the longest
pattern against a full page and all 3937 overlapping matches, as well
as invalid lengths, padding and interleaved commands.

## Single-frame reductions

The [reduction receiver](src/reduce.ves) accepts `BEGIN | length` for
0–4096 bytes. A fresh begin discards an incomplete request. Each
`BLOCK` packs the next 1–7 bytes little-endian into its payload. The
unused high bytes of the last block must be zero. The acknowledgement
includes the cumulative position. A premature `RUN`, extra data or
unexpected read invalidates the exchange and clears the live prefix.

A complete `RUN` hands off exactly once to a local reducer. This handoff
uses the reserved high bit, which cannot travel as a normal reply.
Completion erases the input before reporting `META`. Bits 16 and 17
indicate count and sum respectively. The optional count occupies bits
0–15 and cannot exceed the live byte length. The sum requires two
ordered requests, `GET` then `GET | 1`. A `PART` reply carries the index
at bit 32 and the corresponding 32-bit half below it. The total is
discarded after the second read or an invalid continuation.

The caller validates the whole response before displaying any of it.
`INVALID` signals a failed computation. `REJECT` signals a protocol
error or the absence of a reducer. The worker never supplies keys,
strings or terminal control messages.

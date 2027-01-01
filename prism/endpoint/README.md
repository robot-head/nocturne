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

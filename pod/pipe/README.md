# Page checkpoints for Vesh

This [Vesper package](src/lib.ves) has an empty capability ceiling.
The caller lends a validated [NVSRV001](../../astral/machine/#numeric-worker-descriptions)
reduction, a 20-word cursor and the first page of the input waiting
for acknowledgement. The caller owns the lease and the staging bytes.
The reducer never receives a node handle.

| Words | Meaning |
| --- | --- |
| 0–11 | Byte offset and partial [scanner](../../services/vesh/stream/) state |
| 12–13 | Saturating selected count and sum |
| 14–15 | Closed bit and reserved zero |
| 16 | Number of decoded rows, including filtered rows |
| 17 | Number of committed pages, including an empty last page |
| 18–19 | Unconsumed staging bytes and pending EOF |

`status` returns 1 for ready, 2 for staged, 3 for closed and 0 for
invalid. A zeroed cursor starts ready. `stage` requires the exact byte
and decoded row offsets. It accepts 1–32,768 bytes or a final empty
input. It refuses a second window until the first one drains.

`consume` requires exactly the next 4 KiB or the remaining short page.
Only the last page of a final window supplies EOF to the scanner.
The KMP prefix, a pending CR and an incomplete decimal field can cross
window boundaries. Decoded rows pass the ordered unsigned tests before
accumulation. If any record fails, even after a valid prefix, the entire
page is uncommitted. A closed cursor cannot consume another page.

The cursor alone supplies no integrity or delivery guarantee. The
provider must bind the recipe, cursor and remaining bytes in a single
durable lease update before acknowledging an advance.
Run `sh scripts/test-pod.sh` for the [state tests](../../tests/pod-pipe/).

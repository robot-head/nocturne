# A two-task endpoint

The [dispatcher](src/lib.ves) holds two register banks and one synchronous
word channel on the privileged stack. Its [source ceiling](Loom.toml)
is empty. The board owns the page tables and the actual return to user
mode. The two parties are fixed at boot. Neither may select a new peer.

A separate address space runs the service. Only the client can retype a
frame, install a mapping, access the serial device or submit block I/O.
The service has private fault upcalls, a timer and one endpoint. The
dispatcher gives it selector zero and a permanently absent user window.
The board must switch the root whenever `serving` changes and must
restore the client before acting on a hardware request.

The ordinary three-argument syscall convention applies. For operation 5,
argument one selects a method, argument two carries a 63-bit value and
argument three must be zero. Bit 63 in a result marks delivered data.
Single-task images deny this operation.

| Method | Caller | Behavior |
| --- | --- | --- |
| 1 | Client | Block until the service replies or fails |
| 2 | Service | Receive one request, waiting if necessary |
| 3 | Service | Reply once to a received request and resume the client |
| 4 | Client | Read service ticks, root switches, preemptions or completed calls by index 0–3 |

Failures return an untagged status. The dispatcher denies a repeated
receive or unsolicited reply. A fault without an upcall or service exit
returns 32 to a pending caller. Running for 128 service ticks without
completing a request terminates the worker and returns 110. A blocked
receiver consumes no ticks. A future call on a closed endpoint returns 32.
Operation 4, method 5 yields to the other runnable task.

At each timer or yield the dispatcher submits an eligibility mask and
round-robin order to the [scheduling rule](../../grafts/src/policy.ves).
The board calls the total decision function while the linear Machine
continuation is live. The tenant handler uses the same validator and
translates refusals into its local Fail effect.
A pending client and a receiver waiting for a request stay off the run
list. The tests cover both rendezvous orders, role checks, register
preservation, preemption, worker failure, timeout and single-task behavior.

## On the boards

Each image carries either one linked program or an independently
admitted pair. The two tasks use the same virtual addresses. In a
paired image the worker's physical slot starts 2 MiB after the
client's. Both have their own code, read-only data, writable data
and 384 KiB stack. Code starts at 0x400000 and occupies at most 1 MiB.
Only the pages that intersect the admitted executable are mapped RX.
The next two 128 KiB slots, at 0x500000 and 0x520000, hold constants
and private data. The packed image has a 1.25 MiB extent. There are
64 unmapped pages below the loan window
at 0x580000. A second page at 0x581000 exercises domain protection.
The next 30 pages are an unmapped guard. The stack runs from 0x5a0000
through 0x5fffff. The one-page built-in acceptance task uses only the
top page of its stack. Tables 8–11 form a second root and private path
to the user leaves. Only supervisor mappings are shared.

Rebuild the board and both tasks together when upgrading from the
previous 1 MiB layout. The loan moved from `0x480000` to `0x580000`.
An old client cannot use the new board's window. Astral checks the
three ELF segments and rejects the old addresses before launch.
Recreate signed boot generations from the matching source tree.

RV64 switches Sv48 roots on hart zero and fences translations.
Other harts service client invalidations. Arm uses separate TTBR0
roots with ASIDs 1 and 2. x86 switches CR3 with PCID and PGE clear.
The secondary address space has no mapping for the loan or its
neighbour, even when hardware overlays are supported.

Run `bin/nocturne test` from the repository root. In addition to the
shell session, [two test capsules](../../tests/paired/) exchange
four words and store different cookies at the same virtual address.
Each round checks the worker's one-shot fault upcall while the client
holds a live mapping. A second fault must close the channel. A
separate run stalls the worker until timer interrupts exhaust its
budget. Both runs must retire the client's donation.

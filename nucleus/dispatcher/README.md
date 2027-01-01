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
round-robin order to the [scheduling handler](../../grafts/src/policy.ves).
A pending client and a receiver waiting for a request stay off the run
list. The tests cover both rendezvous orders, role checks, register
preservation, preemption, worker failure, timeout and single-task behavior.

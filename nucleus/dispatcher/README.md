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

## Reflecting a peer

A serial pair linked with a nonzero `reflection_entry` replaces the word
channel with a supervisor in user space. Only this client gets an NX alias
of the other task's frames, starting at 0x600000. The alias excludes
the loan, preserves guard holes and cannot write code or constants. The reverse
alias is absent. Device grants, SMP and display are excluded by the linker.

The client uses operation 5 with a zero third argument. Method 5 starts
the task once with an aligned stack in the peer's stack range. A trap
returns the top bit plus the call sequence. While the peer is stopped,
method 7 reads a general register by slot (0–31). Methods 5 and 6 resume
with the result high bit clear or set. Return PC, status and all other
registers stay under kernel control. On x86-64 method 8 sets the stopped
peer's FS base (slot 15) to an address below 0x600000. Arm saves and
restores TPIDR_EL0 per task, and RV64 already preserves tp. Only the next
trap enables a new resume. The client can still use the console and exit.

While the peer is stopped at a trap, method 9 can change one leaf in
its initially unmapped private arena `[0x540000, 0x580000)`. The argument
is the granule-aligned guest address ORed with 0 (absent), 1 (read)
or 3 (read/write). Each address selects one fixed frame. The client
retains a writable NX alias at guest address + 0x200000 so it can clear
or populate the frame before making it visible. The adapter removes
the old mapping and invalidates translations for address space 2 before
installing a new NX leaf. The client cannot choose a physical address.

There are four possible register banks within that **one** address
space. Bank 0 starts live. After a trap, the supervisor may make one
selection before resuming the peer. All selections run while the peer
is stopped. They preserve its program counter and flags.

| Method | Value | Effect |
| --- | --- | --- |
| 10 | `bank << 48 \| tls << 24 \| sp` | Copy the current continuation to a vacant bank, set the stack and select it |
| 11 | Live bank index | Park the current continuation and restore another |
| 12 | Live bank index | Retire the current continuation and restore another |

Bank indices run from 0 through 3. The stack must be aligned to
16 bytes on Arm and 8 bytes on RV64 and x86-64 to allow a pushed argument
with space immediately below it in a writable region of the user
layout. The supervisor checks page permissions. A zero TLS field
inherits the existing pointer. Otherwise the field encodes the
pointer plus one, with the pointer below the end of the slot. Arm saves TPIDR_EL0
and FP/SIMD, x86 saves FS and FXSAVE64 state, and RV64 preserves
`tp` in the integer bank and all F/D registers and `fcsr` separately.
Each port retains sole access to its FP
images. A copy inherits the source bank's current FP state.

No native syscall decoder sees the peer's call. An invalid return PC or
fault closes the endpoint with 32. A slice lasting 128 timer ticks closes
it with 110. The [board probe](../../tests/paired/reflect.c) checks the
initial stack, register access, negative result, alias direction, bank
switches, retirement, thread state and terminal fault on RV64, x86-64
and both Arm page sizes.

## On the boards

Each image carries either one linked program or an independently
admitted pair. Ordinary tasks use the same virtual addresses. In a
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

The reflected peer alone can describe a different static layout in
the immutable `worker_text` word. Bit 63 selects the layout. Bit 62
selects a zero-based RV64 slot with 64 KiB left unmapped at the bottom.
Bits 0–20 give the exclusive byte end of code. Bits 21–29 and 30–38
give the first executable and first writable 4 KiB page numbers.
Bits 39–61 must be zero. Both boundaries must also respect the board
granule. The dispatcher checks the exact PC range on entry and on
each trap. Within the 1.25 MiB payload all other pages below the
writable boundary are read-only, including any sealed RELRO range.
The stack, guards and private mapping arena keep their slot offsets.
The user supervisor always sees non-executable aliases at the same
offsets from `0x600000`. For low RV64 guests, the privileged QEMU
finisher is reachable at `0x10004000` in both roots because guest
data can now occupy virtual address `0x100000`.

The top two bits `01` select a separate two-image profile for a
reflected program with an interpreter. The first image starts at
`0x400000` and the second at `0x500000`. Each field is relative to
its own base.

| Image | First RX page | Exclusive RX byte end | First RW page |
| --- | --- | --- | --- |
| Interpreter | 20–25 | 0–19 | 26–33 |
| Program | 52–55 | 34–51 | 56–61 |

The page numbers count 4 KiB units. Both pairs of permission boundaries
must respect the board granule. Each RX range must start before its
byte end and finish by the first writable page. The linker starts in
the interpreter. Traps from either RX range can be reflected, including
system calls in the program after relocation. An instruction in the
zero padding past either byte end cannot serve as a resume address.
The supervisor mapping has no execute rights. The peer-leaf operation
also admits a one-way transition from writable image data to read-only
for GNU RELRO. It cannot introduce write or execute access to an image.

Rebuild the board and both tasks together when upgrading from the
previous 1 MiB layout. The loan moved from `0x480000` to `0x580000`.
An old client cannot use the new board's window. Astral checks the
three ELF segments and rejects the old addresses before launch.
Recreate signed boot generations from the matching source tree.

RV64 switches Sv48 roots on hart zero and fences translations.
Other harts service client invalidations. Arm uses separate TTBR0
roots with ASIDs 1 and 2. x86 uses [PCIDs 1 and 2](../ports/#tagged-address-spaces)
if both PCID and INVPCID are present. Otherwise CR3 reloads flush all
non-global translations. Both profiles keep the global bit clear.
The secondary address space has no mapping for the loan or its
neighbour, even when hardware overlays are supported.

Run `bin/nocturne test` from the repository root. In addition to the
shell session, [two test capsules](../../tests/paired/) exchange
four words and store different cookies at the same virtual address.
Each round checks the worker's one-shot fault upcall while the client
holds a live mapping. A second fault must close the channel. A
separate run stalls the worker until timer interrupts exhaust its
budget. Both runs must retire the client's donation.

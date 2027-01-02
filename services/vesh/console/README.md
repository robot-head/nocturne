# Guest Vesh

`bin/nocturne run` boots the RV64 virt board. Select `aarch64` or
`x86_64` for the other ports. Use `--harts 1` through `--harts 4` on
RV64. See the [RV64](../../../nucleus/rv64/) and
[Arm and x86](../../../nucleus/ports/) guides for QEMU and Zig versions.

```sh
bin/nocturne run riscv64 --harts 2
bin/nocturne test aarch64
bin/nocturne build x86_64 -o build/my-images
bin/nocturne build --archive build/nocturne-qemu.zip
(cd build/my-images/x86_64 && sha256sum -c SHA256SUMS)
sh build/my-images/x86_64/boot.sh
```

`build` and `test` default to all three machines. The export contains the
linked board, two admitted user ELFs, a transcript, checksums and a
standalone QEMU launcher. The x86 launcher uses the Multiboot binary and
accepts the board's success status 33. Checksums detect accidental changes.
Authenticate the distribution separately before running a copied launcher.

`bin/nocturne run x86_64 --bochs` uses the same two tasks in a private
Bochs 3 serial machine. Add `--la57` for the five-level paging variant.
See [tagged address spaces](../../../nucleus/ports/#tagged-address-spaces)
for setup and tests.

Add `--display` for a [1024×512 guest terminal](../../../vesperglass/terminal/).
Add `--keyboard` to accept input in the QEMU window. The console also
reads the launching terminal. Use `--capture FILE.png`
with `run` to capture the final prompt without a window. The output path
must be new. An empty script captures the login screen. Supply at most
64 KiB of commands, with an optional `exit` on the last line.

```sh
bin/nocturne run aarch64 --capture build/login.png </dev/null
bin/nocturne build --display --keyboard --archive build/nocturne-display.zip
printf 'oxbow load greeting\nprism vscan e\nprism sysinfo\n' |
  bin/nocturne run x86_64 --volume build/display/x86_64/evening.oxbow --capture build/card.png
NOCTURNE_HEADLESS=1 sh build/display/riscv64/boot.sh
```

For [signed profiles](../../../astral/#booting-a-signed-machine),
the selected machine must already grant display access. To accept
window input, authorize `--allow-keyboard` when creating the store
and include `--keyboard` at build, signing and launch.

The graphical launcher enables a display by default. Both `boot.sh` and
`volume.py` honor `NOCTURNE_HEADLESS=1` to suppress the window while
keeping the guest's display grant. The ZIP includes the font notice.

The [Vesper entry](src/lib.ves) runs in U-mode, EL0 or CPL3. The
[shared entry stub](../../../nucleus/user/entry.S) and [C glue](task.c)
provide trap entry, bounded byte access to the task's frame and compiler
support functions. The loader checks the three segments of each ELF
before the build embeds them. The default shell has a 4096-byte frame retyped on login.
Its wallet changes after a successful mapping syscall. A volume and a
broker grant are optional on each board. The shell has no process launch
authority.

`prism sysinfo` reports the [boot profile](../../../nucleus/ports/),
translation page size and serial or display grant in the running guest.
On x86 the image line includes `CET SHSTK` when the board has enabled
a separate shadow stack for each task. `IBT` indicates that the CPU also
checks indirect jumps and calls. Try both with `bin/nocturne run x86_64 --bochs --la57`.
The standard launcher identifies itself as `virt`. The 16 KiB Arm
launcher keeps that name and reports the larger page size. The m1n1
fixture uses `m1n1` and the UEFI image uses `uefi`. The shell's editable
frame stays limited to 4 KiB on every profile.

Try these commands after the splash.

```text
prism sysinfo
frame put "twilight | dawn"
prism vscan "i"
frame unmap
prism ps-cap
frame map
frame show
prism pulse-top
frame scrub
exit
```

`prism vscan "i"` returns `matches=2 2 4`. The [second task](../worker/)
receives a copy of only the live note and the decoded pattern using a
[word endpoint](../../../prism/endpoint/). It calls the same literal
scanner as the host. Offsets are zero-based bytes and include overlapping
matches. A scan needs a nonempty pattern and a mapped note. The service
has its own user root and stack, with no console, disk or frame grant.

A scan can cover the entire 4096-byte frame. The worker matches across
seven-byte IPC packet boundaries and returns a bit mask of match endings
per packet. The shell checks the mask positions and final count before it
prints anything. Both `vscan` and `prism vscan` accept one row (`|>`) or
tile (`|>>`) pipe to `vsort`, `vtop` or [`vrel`](../query/). All three
consume the same offset set in the initial task. A relation accepts
one unsigned comparison (`--eq`, `--gt`, `--ge` or `--lt`) paired
with `--field`, a count, a sum, or a combination. The visible fields
are zero-based byte `offset`, byte `length` and one-based `line`.
The `@` prefix is optional. The shell checks the complete query before
contacting the worker. With no aggregate, a filter prints the selected
offsets in order.

`vtop` returns the first ten matches. Pass `--limit=N` (1 to 65536) to
change the count or `--tail` to take the last matches in input order.
With `--by`, it chooses the greatest keys first, or the least keys with
`--tail`. `vsort` orders the whole set by increasing offset by default.
It accepts `--by` and `--reverse`. Both tools keep ties in input order.
For example, in a note containing two lines of `aaa`, the command
`vscan aa |> vtop --by=@line --limit=3` prints `matches=3 4 5 0`.
Each match has the same width, so even a reverse sort by length leaves
the original sequence intact.

```text
vesh> frame put ababa
vesh> prism vscan aba |> vsort --reverse
matches=2 2 0
vesh> vscan aba |>> vrel --count
{"count":2}
vesh> frame put "aaa\naaa"
vesh> vscan aa |>> vrel --field=@line --eq=2 --count --sum=offset
{"count":2,"sum":9}
vesh> vscan aa |> vrel --field=offset --ge=1
matches=3 1 4 5
```

With a display grant, send a scan to [Conduit](../../conduit/) using a
tile pipe. The grid shows the first 16 matches in byte order with their
length and one-based line number. The plot counts match starts in up to
32 consecutive byte ranges. Its caption gives the bin width in bytes.

```text
vesh> frame put "evening star, evening sky"
vesh> vscan e |>> conduit --grid
matches=4  grid rows=4
vesh> vscan e |>> conduit --plot
matches=4  plot bytes/bin=1
```

Change the search pattern to `evening` to see two matches. The same
commands work on a note read from Oxbow or fetched from the broker.
Serial-only guests report `display unavailable`.

`prism ps-cap` lists the two roles. `prism pulse-top` reads both tasks'
timer counts and the dispatcher's switch, preemption and reply counters.
A reply completes one packet. A search takes several packets. The
[board tests](../../../nucleus/dispatcher/) exercise the separate roots,
faults and timeout paths.

The note survives an unmap and remap. A scrub clears every byte. Exit
remaps the page if necessary, clears it, unmaps it and retires the
donation. The kernel powers off QEMU. The shell also accepts `help`,
`echo TEXT`, backspace, Ctrl-C to cancel a line and Ctrl-D at an empty
prompt to exit. The [shared scanner](../../syntax/) handles quoting. This
profile accepts a single word or quoted string for TEXT. Other pipelines,
variable expansion and the rest of the [host Vesh](../) language are
unavailable.

Press Tab to complete a command, flag or field. For example, type
`vscan e |>> vrel --sum=@o` and press Tab. The editor inserts `ffset`
and waits for Enter. An ambiguous prefix such as `prism p` prints
`ps-cap pulse-top` and restores the line. Tab on an unknown prefix
leaves it alone. Completion never submits the line.

The [completion engine](../query/src/prompt.ves) uses the scanner and
the same relation parser as Enter. It considers the current mapping,
device grants, pipe type and previous flags. A read-only volume offers
`oxbow get` and hides `oxbow save`. The [64-lane gate](../../preview/lane/)
checks shapes and authority in eight groups of at most 256 fuel each.
Completion has an empty effect ceiling and never reads the disk, frame
contents or network. The fuel bound covers the gate. No interactive
latency guarantee has been measured.

Command lines are printable 7-bit ASCII. An invalid byte or more than 160 bytes
invalidates the whole line. On a pipe, `bin/nocturne run` accepts up to
64 KiB, sends a final exit and checks the returned boot and retirement
markers. Close any Folio draft first. For a standalone launcher, include `exit` explicitly. The
automated session checks the exact response and worker reply counts, including
rejected input, the [brand](../../../brand/) strokes, timer monotonicity and the state of
the mapping. A live proof count requires an attestation service, so the
serial card reports its absence.

## Inspect and patch bytes

`prism vwire` reads the current frame. With no arguments it validates
the whole note as displayable UTF-8. Use `--format=raw` for an escaped
preview of arbitrary bytes. The following example changes one byte and
reads the same pair of bytes as a big-endian number.

```text
vesh> frame put ab
2 bytes written
vesh> prism vwire --format=hex
6162
vesh> prism vpatch --offset=0 --width=1 --value=65
patched 1 byte at 0
vesh> prism vwire --width=2
{"offset":0,"width":2,"value":16738}
vesh> frame show
Ab
```

Word reads default to four bytes at offset zero. Set `--width` to
1, 2, 4 or 8, use decimal byte offsets and values, and pass `--little`
for little-endian reads or edits. A patch requires all three numbers
and cannot extend the note. Both commands require a mapped frame.

The formats `hex`, `unhex` and `frame` print an escaped preview unless
you append `|> frame put`. This sink replaces the note only after the
entire conversion succeeds and fits in 4096 bytes. For example,
`prism vwire --format=frame |> frame put` wraps displayable text in a
Conduit NCD1 envelope. Use `prism vwire --format=inspect` to validate
the envelope and read its kind, schema, row count and payload size.
To persist a change, save the note to a writable Oxbow volume.

## Edit a frame in Folio

Enter `frame put dusk` and then `folio`. The editor opens at the end
of a private copy of the mapped frame. Type ` sky`, press **Ctrl-O**,
then run `frame show`. You should see `dusk sky`. Try `folio` again
and press **Ctrl-C** to discard a change.

| Action | Either input | Also in the QEMU window |
| --- | --- | --- |
| Left, right, up, down | Ctrl-B, Ctrl-F, Ctrl-P, Ctrl-N | Arrow keys |
| Line start or end | Ctrl-A, Ctrl-E | Home, End |
| Delete before or after the caret | Backspace, Ctrl-X | Backspace, Delete |
| Undo, redo | Ctrl-Z, Ctrl-Y | |
| Print position and line excerpt | Ctrl-L | |
| Apply to frame | Ctrl-O | |
| Discard and return to Vesh | Ctrl-C or Ctrl-D | |

Use the Ctrl combinations for movement on the serial terminal. The
serial reader accepts UTF-8 and prints escaped bytes around a `<|>`
caret. It does not interpret terminal escape sequences. Enter inserts
LF and Tab inserts a literal tab. The [graphical view](../../../vesperglass/terminal/#folio)
uses an ASCII font. F12 can inspect an open draft. Both input sources
share one editor, and edits are visible on serial even if discarded.

A [page](../../../folio/page/) holds up to 4,096 bytes of valid UTF-8
and 128 reversible edits. Applying clears any unused frame bytes.
To edit a file, use `oxbow load FILE` before opening Folio. Check the
load succeeded. Saving requires a separate `oxbow save FILE` command
and a [writable volume](#editing-an-oxbow-volume). Exiting discards
unsaved frame contents.

## Read a document in Lumen

The guest reader runs on both serial and graphical builds. Try a short
document, then edit it with [Folio](#edit-a-frame-in-folio).

~~~text
frame put "<h1>Evening</h1><p>One note, two views.</p>"
lumen
frame show
~~~

Run `lumen 2` for page two of a longer note. To open a file, first use
`oxbow load FILE` and check that it loaded. A document must fit a
4 KiB frame and satisfy the [strict HTML profile](../../../lumen/#reading-small-documents).
The reader leaves the source intact. Serial lines start with `| `. The
graphical view labels the text as untrusted. Neither view runs scripts,
opens links or requests embedded resources.

With a [broker grant](#one-origin-per-guest), `lumen "URL"` issues
one GET and uses a temporary buffer. Quote the URL. For example,
`lumen "http://127.0.0.1:8000/" 2` requests page two with a **fresh GET**
under a matching loopback grant. For stable pagination, load the
document once with `prism fetch "URL"` and use `lumen` on the frame.
Only the direct URL form displays a broker origin.

The console sends one document over the [worker endpoint](../../../lumen/reader/src/endpoint.ves)
in seven-byte chunks. The worker has no frame, disk, keyboard, display or
network grants. It returns [bounded lines](../../../lumen/view/) with
semantic roles. The console checks the whole response before printing.
The panel source comes from the console, independently of the worker.
This single-worker profile shares the endpoint with Prism and optional
compiled reductions. It has one broker origin per boot.

## Running a compiled pipeline

Bind one [Vesh service](../stream/) when building or launching an image.
A guest reduction accepts a single frame and ends in `vrel --count`,
`vrel --sum=FIELD` or both. Its input can come from `frame put`, an
Oxbow load or a broker response. Invoke it explicitly with `prism service`.

```sh
printf 'frame put "0,3,50,200,9,0\\n0,4,49,200,8,1"\nprism service\n' |
  bin/nocturne run riscv64 --service examples/vesh/slow.vesh
# {"count":1,"sum":50}
```

The [build adapter](../../../scripts/guest_service.py) checks the script
under an empty wallet and specializes the pipeline before linking.
The generated worker retains the fixed `Worker` interface with only
`receive_word` and `reply_word`. It shares that endpoint with ordinary
`vscan`. The worker uses integer comparisons over 16-row tiles because
it has no grant to borrow vector registers. It never sees the client
mapping, a volume handle or a network endpoint. A [typed exchange](../../../prism/endpoint/#single-frame-reductions)
checks packet positions and returns only the requested unsigned fields.
The client supplies all display labels.

A guest with no bound reduction reports `service unavailable`.
Malformed metrics report `service rejected input`. Each request starts
with fresh reduction state and leaves the live frame unchanged. The
`--service` option on a [signed generation](../../../astral/#signed-frame-reductions)
must reproduce its exact service descriptor. Omission requests the
standard worker. Use `bin/nocturne test` to exercise the same service in all
three guests, including a full 4096-byte telemetry page loaded from Oxbow.

## Portable images

`--archive FILE.zip` packages the selected boards under `nocturne/`.
It checks the SHA-256 inventory and CRCs before replacing a prior ZIP.
The boot transcript contains live timer values. Two archives from fresh
boots can have different bytes even with identical executable images.

On Linux, unzip the archive and run the following from its `nocturne/`
directory. Only QEMU and Python 3 are needed to run the example.
`boot.sh` still starts with no disk.

```sh
(cd riscv64 && sha256sum -c SHA256SUMS)
python3 riscv64/volume.py riscv64/evening.oxbow
```

At the prompt use `oxbow get welcome`, `oxbow load greeting`,
`prism vscan e` and `exit`. Make a copy before trying the write grant.

```sh
cp riscv64/evening.oxbow my.oxbow
python3 riscv64/volume.py my.oxbow --write-volume
```

Substitute `aarch64` or `x86_64` in the commands above to use either
of the other boards. The same copy can move between architectures
after each clean shutdown.

The launcher checks the board digest before opening the volume. It
boots a private copy of the verified `volume-ro` or `volume-rw` image.
RV64 and Arm boot the ELF. The PC boots a Multiboot `.bin` and includes
its matching ELF for inspection. Only status 33 signals PC success.
The distribution must come from a trusted source. A replacement script
could supply its own expected digests.

## Reading an Oxbow volume

`bin/nocturne run riscv64 --volume IMAGE` opens an existing regular
[Oxbow image](../../oxbow/) read-only and holds an exclusive advisory
lock for the session. QEMU receives the open file descriptor. The
initial task's wallet includes `oxbow:r`. The Prism worker has no volume
grant. Run `bin/oxbow IMAGE verify` before or after boot for an
independent host mount check. The same options apply to `aarch64` and
`x86_64`. All three targets use the same on-disk format and recovery code.
RV64 and Arm use modern VirtIO MMIO. The [PC port](../../../nucleus/ports/)
binds one modern VirtIO PCI function.

```text
oxbow info
prism lsd
oxbow list notes
oxbow get "notes/faint star"
oxbow load notes/readme
prism vscan e
```

The guest reads both checkpoints and all eight log slots using the
[recovery service](../../oxbow/recovery/). It keeps the validated root
in private memory until exit. Each file read checks the page checksum
and zero padding again. `get` escapes control bytes except tabs and
line feeds. `load` replaces the note only for a readable text file of
at most 4096 bytes. The shell copies the note out of the mapped loan
during I/O, then restores the note and zeroes all unused bytes. An
unmapped loan prevents access to storage. Names are case sensitive.
Absolute and relative paths start at the root. Empty components,
`.` and `..` are rejected.

## Editing an Oxbow volume

`bin/nocturne run riscv64 --volume IMAGE --write-volume` grants the
initial task read and write access to the entire image. The wallet shows
`oxbow:rw`. The launcher still holds the exclusive file lock. An image
must already have at least one recoverable Oxbow checkpoint.

```text
oxbow mkdir notes
frame put "evening star"
oxbow save notes/message
prism cp-ref notes/message backup
oxbow put notes/message "after midnight"
prism xmv backup original
oxbow get original
prism unlink notes/message
oxbow remove notes
oxbow checkpoint
```

`save` writes the note. `put` writes a word or quoted text without
changing the note. Both support an empty file. These writes fit one
page. The 160-byte input limit applies to the command line. A saved
frame can include all 4096 bytes, including NULs. `prism cp-ref`, `xmv`
and `unlink` also accept the spellings `oxbow reflink`, `rename` and
`remove`. A move or clone requires a vacant target. Directory traversal
checks search permission. The Vesper volume library checks parent and
file permissions, directory ancestry and the proposed root.

After a successful change, the console prints the committed generation.
The [publication planner](../../oxbow/#publishing-a-recovered-root)
orders writes and waits for each VirtIO flush. `oxbow checkpoint` saves
the current root in both slots and releases pages retained only by older
versions. A failed write can be durable. The task refuses further disk
operations until the next boot and keeps the note available.

## One origin per guest

The default QEMU command has no NIC. Grant a single HTTPS origin for
one run. The example expects the named server to return a body that
fits the frame. Quote URLs so punctuation remains part of the argument.

```sh
bin/nocturne run riscv64 --net-origin https://example.org
```

```text
prism net-cap
prism fetch "https://example.org/"
frame show
prism vscan Example
```

For a local service use `--local-origin http://127.0.0.1:8000`. Only
literal loopback addresses are accepted for this option. The two flags
are mutually exclusive. Portable exports are offline. For a
[signed profile](../../../astral/#booting-a-signed-machine), the grant
must match the signed canonical origin. Volume and display grants are
independent.

The [broker](../../../scripts/guest_network.py) owns the upstream
connection and enforces the origin. The guest has a private Ethernet
peer with no route to a host interface, general DNS or raw socket API.
A GET returns at most 4096 bytes in up to four validated replies. The
`prism fetch` command commits the new frame only after complete delivery. An empty body
clears the frame. A denial or excess length preserves its old contents.
`frame show` escapes control bytes, non-ASCII bytes and backslashes.
With an explicitly writable volume, `oxbow save FILE` writes the bytes
without escaping. A remap is required before any of these operations.

`bin/nocturne test` runs the network checks on a temporary local
HTTP server. It checks permission failures, one request per body,
binary transfer, persistence, a live display and guest shutdown.

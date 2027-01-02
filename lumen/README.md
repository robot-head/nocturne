# Lumen

## Reading small documents

The [page layout engine](reader/src/) consumes up to 4 KiB of UTF-8
under an empty capability ceiling. It shares the [HTML tokenizer](html/)
with the desktop renderer. Its strict profile requires paired tags,
supports up to 64 open elements and 512 events, and checks the tail even
when the caller only requests the first page.

Each page contains up to 16 lines of 84 printable cells. The engine
distinguishes titles, headings, paragraphs, list entries, quotes and
preformatted text. It decodes common entities, uses image alternatives
and folds unsupported Unicode scalars to one fallback cell each.
Scripts, style sheets, embedded frames, templates and hidden elements
produce no text. The reader never loads a subresource or follows a link.
It provides a reading view with a fixed layout, without CSS or scripting.

The [page validator](view/) bounds every record before presentation.
The [native tests](../scripts/test_lumen_reader.py) compare wrapped
text with an independent implementation and check Unicode, malformed
tails, nested elements, page boundaries and complete document limits.

## Origin capsules

The supervisor interns a canonical scheme, ASCII host and explicit port under
a random private epoch. Each navigation takes a fresh surface and arena number,
even at the same address. Opening 200 same-site pages still produces 200
different pairs. A full table refuses the next open. Closing a surface
invalidates its pending requests. The Vesper capsule transfers the origin
record under unique ownership and checks both epoch and surface on restore.
At this boundary the arena is an identifier, with storage owned by the
embedding host.

The host supervisor owns the origin table, HMAC key and approval callback.
Only a renderer's individual request data crosses into that supervisor.
The MAC covers the entire canonical destination, the session, the operation,
the request number, the body digest, any authorization value and the taint
flags. Pending requests are consumed under a lock before I/O. The Vesper
decision consumes separate linear grants for the origin and the action.
Actions can come from an exact declarative rule or a one-use trusted receipt
bound to the surface and authenticated request. Page requests start tainted.
Cross-origin page reads require an action even without a query. Frame loads
are opaque and HTTPS downgrades fail. A network grant never implies
permission to send a bearer token.

The host uses a conservative URL subset. Use an ASCII DNS name or literal
IP address. Omit user information and fragments. Non-default ports are
part of an origin. Only exact IPv4 and IPv6 loopback literals qualify for
the separate local grant. Neither wildcards nor a bare host grant access.
The Vesper ceiling applies to the compiled packages. Python adapters and
their callers run in a trusted host process.

Run the compiler, linearity, replay and host checks with
`sh scripts/test-lumen.sh` from the repository root.

## Network broker

Install the [host dependencies](../tools/requirements.txt). Grant an exact
origin for a single session. The following inspection performs no DNS lookup.

~~~sh
bin/prism --net-origin https://example.org net-cap
bin/vesh --net-origin https://example.org -c 'net-cap [@net=api_grant]'
~~~

With a server you control on port 8080, these commands fetch a response
body. A missing binding or a nonmatching stage grant stops the request.

~~~sh
bin/prism --local-origin http://127.0.0.1:8080 fetch http://127.0.0.1:8080/
bin/vesh --local-origin http://127.0.0.1:8080 -c 'fetch [@net=api_grant] "http://127.0.0.1:8080/"'
~~~

Repeat `--net-origin` as needed. Supply `--http3 ORIGIN` for HTTP/3 on a
granted HTTPS origin. HTTP/1.1 and HTTP/3 verify the name on the certificate.
Cleartext HTTP is limited to explicit loopback grants. The broker pins one
address through both OPTIONS and the data request. It declines mixed
public and private DNS answers, redirects, automatic retries, cookies,
response compression and bodies over 4 MiB. It never consults proxy variables.
An optional Vesh secret token requires `--credential-url` with the complete
HTTPS URL. Neither logs nor grant inspection echo tokens. For embedded pages,
`--allow-frame SOURCE_ORIGIN EXACT_URL` permits that particular iframe on
an already granted origin.

The host [broker](../scripts/lumen_network.py) exchanges request and
completion identifiers through the [Vesper Chorus](../services/rendezvous/)
three-party projection. The Python transport handles the byte stream.
Cross-origin reads require CORS. Binary POST and credentialed requests
preflight before sending data. WebSockets send one binary message and
receive one response per grant. There is no general-purpose socket in the
renderer. The loopback suite creates a temporary CA and leaf certificate
and exercises both TLS and QUIC with certificate verification enabled.

## DOM generations

Each snapshot has one root, at most 16,384 rows and at most 64 active
ancestors including the current node. A Vesper `SlotArena` holds the
ancestor chain and region-branded `NodeId` values during the index pass.
Text nodes and iframe placeholders cannot own children. The pass checks
the arena and generation on every row and publishes child counts, sibling
links and subtree limits. A structural mutation constructs a candidate
generation and swaps it in only if the old head is still current.

The host retains immutable row data under a 64 MiB encoded budget. The
budget counts the wire representation, not Python memory usage. A new
[worker](renderer/) runs each index pass with pipes for input and output,
a closed descriptor table beyond standard streams and an empty environment.
Only that wrapper has the pipe FFI grant. The [DOM package](dom/) has
neither heap growth nor filesystem or network imports.

Before reading the first byte, the Linux worker installs its
[seccomp filter](renderer/c/confinement.c) on every thread and sets
`no_new_privs`. It permits reads on descriptor zero, writes on descriptor
one, private anonymous memory, non-executable permission changes and
the operations glibc needs to create and join Pulse threads. Opening a
path or socket, running another program or writing to another descriptor
terminates the worker. The filter admits little-endian x86-64, AArch64
and RV64 Linux syscall ABIs. An unsupported host or failed installation
refuses the request.

The address-space limit is 512 MiB, CPU time is eight seconds and the
parent enforces a ten-second wall limit. Input and output lengths are
derived from the particular operation before launching the worker.
[Confinement tests](../scripts/test_confinement.py) cover the allowed
pipe, forbidden descriptors, new threads, the memory limit, oversized
and missing output, and cancellation. These limits apply to HTML
tokenization, DOM indexing, selector matching and link choice. The host supervisor,
network broker and compositor are separate trust boundaries.

The core [HTML tokenizer](html/) accepts balanced UTF-8 markup, quoted and
unquoted attributes, void elements, comments, a doctype, raw style/script
data, plaintext and title/textarea text. It handles common optional end tags
for paragraphs, list items, options and table cells. The worker reads at
most 4 MiB and returns a count plus at most 65,536 events. Each event
identifies a kind and two byte ranges in the original input. The host
checks framing, order, bounds and character boundaries before assembling
a snapshot and decoding character references. No implicit network load or script execution occurs during
parsing. Unsupported nesting, duplicate attributes, non-space text directly
in table groups and nested iframe markup are refused. This is a strict document subset. It lacks HTML5 error recovery,
legacy encodings and JavaScript.

## Style matching and sizing

[Lumen style](style/) matches exact tag, ID and class symbols in sixteen
lanes using Prism's profile-polymorphic Vesper selector. The adapter packs
tag, ID and eight distinct class columns. A page can submit up to 256
selector atoms with up to two class requirements each. The isolated
[Pulse worker](cascade/) matches a single tile directly. For larger pages
it splits the tiles into two disjoint output ranges. The explicit work and span grade covers parallel initialization.
The two matching jobs join before the worker publishes any masks.

The track solver distributes whole pixels by cumulative shares, including
the last pixel of each equal-track grid row. Flex shrinkage respects each
item's minimum. When the minimum widths and gutters exceed the container
the parent must clip overflow. The test suite compares serial and parallel
matching with an independent scalar implementation and exercises 500
deterministic grid and flex configurations.

The [host CSS adapter](../scripts/lumen_css.py) uses tinycss2 to tokenize
embedded and inline declarations. It resolves type, wildcard, ID, and
class selectors, with descendant and child chains up to four components.
It applies specificity, declaration order, inline styles and `!important`
before inheriting text styles from the parent. Supported properties include
text size, color, weight, background color, outer and inner spacing, widths,
equal grid columns, flex growth and gaps. Stylesheets cannot open URLs.
The adapter bounds CSS input, selector count and total matching work.

The [layout tree](boxes/) replaces a node's geometry in its existing
destination hole under `@fip`, retaining its child and sibling. A packed
[reflow pass](reflow/) applies the same per-box predicates to borrowed rows
with an empty effect row. The first pass checks the entire candidate and
the second updates changed cells and dirty bits. The host owns the table
per document, reusing it while its length is unchanged. A new DOM generation
invalidates every older handle. The no-allocation checks cover those Vesper
operations. Constructing and recording the host frame still allocates.

The [page adapter](../scripts/lumen_flow.py) flows text against the same
Open Sans and DejaVu Sans Mono advances as the Vello driver. It composes
blocks, wrapped inline runs, links, preformatted text and frame
placeholders. Visible text, backgrounds and underlines enter VesperGlass's
bounded display list directly. Text shaping is limited to individual glyph
advances. The renderer has no bidi or complex-script shaping engine yet.

## Frame host

A local [field guide](pages/) opens at `lumen:home`. It exercises actual
HTML, inline styling, width media queries, links and the built-in Nocturne
mark. `oxbow:manual.html` reads an explicitly selected file under a directory
grant. A web link cannot enter either namespace. Local pages cannot trigger
automatic network or directory reads.

The [frame host](../scripts/lumen_frames.py) assigns every navigation a
fresh window, capsule, document and draw list. It fits child views into
the visible portions of the parent slots through the VesperGlass view-pair
transaction. Pointer picking uses that same clipped geometry. Parent text
and link lookup never traverse a child document. Recursion stops at eight
levels, 32 views, 31 child requests, 32,768 DOM nodes or 8 MiB of source
per navigation. An unavailable child leaves a placeholder. The broker
honors X-Frame-Options and a subset of CSP covering frame ancestors and
frame sources with exact origins, self, none and wildcard. It does not
implement general CSP or automatic subresource requests.

## Desktop navigation

Use the [VesperGlass build instructions](../vesperglass/) and click the
compass in the dock. To start directly in the local library or capture
the desktop without a window, use the following commands.

~~~sh
bin/vesperglass --url lumen:home
bin/vesperglass --size 1440x900 --url lumen:home --capture lumen.png
bin/vesperglass --image example.img --cwd project --url oxbow:notes.html
~~~

Ctrl+L selects the location. Use Enter to visit, Alt+Left or Alt+Right
to move in the 128-entry in-memory history, Ctrl+R to reload and Ctrl+H
to return home. Escape stops an in-progress navigation. Ctrl+A selects
the top page's rendered text for an X-Ray transfer. Pasting into the
location field never navigates until Enter.

Following a link from a page to another granted origin pauses for review.
Press F12. Read the source and complete destination in the compositor's
opaque prompt. Ctrl+Enter permits just that navigation. Escape declines.
An incomplete display, stale frame, lost focus, outstanding clipboard
offer or software event cannot confirm. The display service checks the
actual scanout receipt and the Vesper seat consumes a linear intent before
the broker verifies and consumes the action. This protects the hosted
input path under the trusted SDL window, display server and Linux host.
A link cannot add an origin grant.

## Headless reading

~~~sh
bin/lumen --json
bin/lumen --follow 1 --follow 2
bin/lumen --image example.img --cwd project oxbow:notes.html
bin/lumen --net-origin https://example.org https://example.org/
~~~

Every visit starts with an explicit address and zero or more link numbers.
The numbers in the JSON result enumerate the rendered top document in
layout order, starting at 1. Text, link labels and titles are untrusted.
The reader never treats them as commands. It takes a private read-only
Oxbow snapshot when given a directory and discards the layer on success
or failure. It has no credential option. Network traffic to a granted
origin is real and cannot be undone.

The Vesper worker handles `UntrustedDomRead` to select a slot in the
current page. Only the broker can authorize a subsequent request. Use
`--allow-action SOURCE_ORIGIN DESTINATION_URL` to allow a specific
cross-origin link between two granted origins. The destination includes
the entire query. This permission is separate from `--allow-frame`.
There is no confirmation fallback in headless mode. Limit each run to 32
navigation steps. The reader does not return child documents or link URLs.

## Window keys

The hosted `Window.crypto` service provides non-exportable, in-memory
AES-256-GCM, ML-DSA-65 and ML-KEM-768 keys. Each of up to 128 keys per
window has a single algorithm and a usage mask. Only asymmetric public
keys cross the export interface. Imported keys can verify or encapsulate.
Encapsulation and decapsulation return separate encrypt-only and
decrypt-only handles. HKDF-SHA256 binds the derived AES key to the
capsule and the Lumen v1 context. AES-GCM messages carry a 12-byte
random IV followed by ciphertext and a 16-byte tag.

Vesper checks the epoch, surface, usage and two opaque handle words.
Each word comparison has a one-unit source cost. Key telemetry is always
redacted. The hosted provider in `cryptography` handles the cryptographic
operations and authentication. There is no claim of a timing proof for
the provider, compiler or Python host. Closing a window drops its table
and releases the provider objects. This is a host API, with no automatic
access for page scripts, no persistent credential store and no guarantee
of immediate physical memory erasure.

## Core Wasm admission

The [Vesper planner](sandbox/) accepts import-free Wasm 1 binaries up to
8 MiB, including optional bounded 32-bit memory, one funcref table, active
constant element and data segments, and custom sections. Its limits are
1,024 pages, 4,096 table entries, 16,384 functions, 1,024 segments and
4,096 sections. A smaller host grant further restricts these limits.
An omitted maximum inherits the grant. A declared maximum must fit.
Explicit reservation failure and a present, zero-size table are distinct.
Every initialization range is checked against the *initial* allocation.

The [host](../scripts/wasm_plan.py) validates types and instructions with
Wasmtime 51 before publishing the immutable plan. The model can then
replay data and element writes in binary order. A later overlapping write
wins. Admission alone creates no executable mapping. There are no module
imports, start functions, passive segments, shared memories or ambient WASI
descriptors in this profile.

## Native integer Wasm

Install the [Logos and Lean prerequisites](../astral/#proof-carrying-grafts)
before running a guest. With the normal Python dependencies installed,
build and run the included example in a fresh volume.

~~~sh
bin/oxbow demo.img new --blocks 96
bin/oxbow demo.img mkdir guests
python3 -c 'import sys, wasmtime; sys.stdout.buffer.write(wasmtime.wat2wasm(open("examples/lumen/count.wat").read()))' |
  bin/oxbow demo.img put guests/count.wasm
bin/lumen --image demo.img --cwd guests --wasm --arg 7 --json oxbow:count.wasm
~~~

The result should be 42. Use --fuel to lower the work limit, --export
to choose a named function, and repeated --arg options for integer
parameters. The optional --arch selects x86_64, rv64 or aarch64. Cross
execution uses the corresponding Linux user-mode QEMU. A guest trap
exits with status 3. A refusal or unavailable checker exits with status 1.
No web page can enable this command or pass it a network grant.

The [translator](../scripts/wasm_lower.py) takes validated integer core
modules with at most 384 operations, 32 functions, 32 local slots per
function, 64 stack slots and 2,048 initial data bytes. It supports i32
and i64 arithmetic, conversions, immutable globals, locals, blocks,
branches, loops, calls, checked indirect calls, grow and memory access.
Calls must form an acyclic graph at most 16 functions deep. The profile
excludes floats, reference expressions, SIMD, multi-value results,
unbounded recursion and host callbacks. The planner may admit modules
that the native profile subsequently declines.

The Vesper runtime stores only written bytes, up to 131,072 entries.
Every dispatch through the integer program uses fuel. Each byte lookup
also spends fuel per inspected write. Local arithmetic helpers have
bounded loops. A trap returns no guest value. The host accepts only
three fixed-size result words from the isolated process.

For every invocation the host regenerates the Vesper source, requests
the verified backend, validates the RX text and optional separate RW
heap, and binds both the source and the complete ELF to the guest's
[descriptor proof](../proofs/). It executes only freshly compiled images
after every witness in the batch passes Lean and Logos. The command
never loads an ELF or a certificate from the volume. The integer
translator, Wasmtime validator, Vesper toolchain, host process boundary
and QEMU where applicable remain trusted. This checks sandbox boundary
theorems and compiler range certificates. Instruction-by-instruction
semantic equivalence of this translator is still an open proof obligation.

## Wasm media

After configuring [Lean and Logos](../astral/README.md) and the
[Vello renderer](../vesperglass/README.md), run these commands.

~~~sh
sh scripts/test-codecs.sh
bin/oxbow gallery.img new
bin/oxbow gallery.img mkdir images
bin/oxbow gallery.img put images/card.webp <card.webp
bin/lumen --media --image gallery.img --cwd images --json oxbow:card.webp
bin/vesperglass --media --image gallery.img --cwd images --url oxbow:card.webp
~~~

The [builder](../scripts/build-codecs.py) fetches four Debian source
archives by HTTPS and checks the byte counts and SHA-256 digests.
Use `--cache DIR` with the test or build script for an offline archive
directory. Zig 0.14.1 compiles only the portable sources. License files go
to `build/codec-licenses`. The bundled reactor contains libwebp 1.6.0,
dav1d 1.6.0, libogg 1.3.6 and HarfBuzz 14.4.0 with HB_TINY.
There are no host imports, WASI descriptors or secondary threads.

Image replies first cross the [one-message Vesper broker](envelope/).
The decoder has no access to the broker pipes.

Enabling media rechecks the exact compiled module once at startup,
which can take several minutes. [Each operation](../scripts/wasm_reactor.py)
gets fresh memory, a new table, up to 16,777,216 units of Wasmtime fuel,
a 64 MiB memory limit and a 4 MiB input limit. A trap discards the
entire instance. The proof replay binds the compiled image to the Wasm
descriptor. This compatibility path trusts Wasmtime and Cranelift. The
integer-only Vesper translator does not cover C and C++ media programs.

WebP and raw 8-bit AV1 OBU files display as image documents. The AV1
reader takes the first picture in monochrome or 4:2:0 with BT.601 or
BT.709 conversion. Unknown matrices default to BT.601. Animated WebP,
other pixel layouts and general video playback are outside this profile.
An HTML image may have a canonical base64 data URL of type
`image/webp` or `video/av1`. The frame tree shares twelve attempts and
one scene's raster budget. Unavailable inline images retain their alt
text. A new DOM generation drops the old decoded frames.

With `--media`, [Lumen](../scripts/lumen_type.py) also sends each new
word to HarfBuzz in the import-free reactor. The host supplies the same
three fixed OpenType faces as Vello. The [Vesper reader](media/src/lib.ves)
checks glyph IDs, horizontal advances, signed offsets and monotonic
UTF-8 cluster boundaries against the original word. Layout uses the
returned advances for hit testing and wraps long words only between
clusters. A ligature or base plus combining mark stays together.
Source text remains in logical order. The display receives positioned
glyphs, including visual-order right-to-left runs. The horizontal word
profile does not implement the full Unicode bidi or line break algorithms,
cross-word shaping, downloaded fonts or fallback font selection.

A frame tree shares up to 1,024 shape calls and 65,536 glyphs per
navigation, including repeats in the output limit. Unchanged words can
be reused on resize within one document generation. The page drops its
cache on mutation. A rejected shape or exhausted budget cannot publish
partial geometry. The default mode continues to use scalar font metrics.
[Media](../scripts/lumen_codecs.py) separately exposes the first packet
of a CRC-checked Ogg start page.

## Legacy HTML and scripts

Install the Rust `wasm32-unknown-unknown` standard library and use the
same renderer and proof tools as the media path. Cargo.lock pins
Servo's html5ever, the reference RcDom and Boa. The release target
is configurable with `NOCTURNE_SERVO_TARGET`.

~~~sh
sh scripts/test-servo.sh
bin/lumen-servo --image gallery.img --cwd images --json oxbow:story.html
bin/vesperglass --servo --image gallery.img --cwd images --url oxbow:story.html
python3 scripts/wpt_projection.py --lane both --cache build/wpt
~~~

The [guest](servo/) parses up to 128 KiB of UTF-8 HTML. It repairs
malformed markup and runs up to eight inline classic scripts in
document order after parsing. Its small DOM surface supports title,
body text, ID lookup, simple selectors and text writes. Time is fixed
and there is no host entropy. Each navigation gets a fresh bounded
Wasm instance. A script that traps, loops past its budget or throws
discards the page. The startup receipt binds this image to the same
boundary checks as the media guest. Wasmtime and Cranelift are trusted.

The guest returns a fixed, scrollable text canvas through the Vesper
display broker. Guest text cannot install links, request child frames,
open a network connection or issue shell commands. This covers a subset
of browser behavior. General DOM mutation, CSS layout, external scripts
and Servo's full rendering engine are outside this guest.

The last command fetches six revision- and SHA-256-pinned files from
Web Platform Tests if absent. It reports matches, differences and
refusals by case for a limited projection of text order. It excludes
whitespace, element structure, attributes and parse errors. The result
does not measure WPT conformance.

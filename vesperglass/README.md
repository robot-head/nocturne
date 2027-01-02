# VesperGlass

The Linux host runs the Constellation desktop with GlassTerm (Conduit),
Folio, the [Lumen browser](../lumen/), [Cartograph](../cartograph/),
[Observatory](../observatory/), [Keystone](../keystone/) and [Loupe](../loupe/).
Install the [Python dependencies](../tools/requirements.txt).
Use the Vesper installation and source checkout in the [build guide](../README.md).
Install SDL2, a Vulkan compute driver, Rust with Cargo, Open Sans and DejaVu
Sans Mono. The [Vello port](vello/) pins its Rust dependencies with Cargo.lock.
Mesa lavapipe can run captures on a machine without a physical GPU.

Run from the repository root.

~~~sh
sh scripts/build-vello.sh
bin/vesperglass
bin/vesperglass --size 1560x910 --capture desktop.png
bin/vesperglass --url lumen:home --capture browser.png
bin/vesperglass --app cartograph --image example.img --cwd project
bin/vesperglass --app observatory --sys --trace
bin/vesperglass --loupe nocturne.pdf
~~~

The capture command creates a new file. It does not open a host window.
The Cartograph example uses the Oxbow image created below.
The [PDF worker](../loupe/#decoders-and-limits) needs the Linux
Poppler GLib, Cairo and libseccomp runtime libraries.
The terminal uses the same checked Vesh plan and Conduit lanes as the command
line. Startup runs `prism sysinfo`. Values reflect this session, including the
host account and wallet. A plain launch grants no directory.
GlassTerm keeps the original ASCII card in scrollback. When it would
wrap through the emblem, the pane shows the vector mark beside the
account and the same system fields below. Widen the pane to see the
ASCII card again.

## Compute tiles

The same build provides a headless `nocturne-vello --tile` mode.
It accepts fixed, little-endian requests on stdin. A 16-byte header
contains `NGP1`, a 32-bit sequence starting at 1, a 32-bit kernel ID
and a 32-bit dimension N. Each request has one raw response on stdout.

| ID | Operation | Input words | Output words | Limit |
| --- | --- | --- | --- | --- |
| 1 | Exclusive prefix scan | N | N | 1–4,096 elements |
| 2 | Row-major matrix product | 2 × N² | N² | 1–32 rows |

Every word is an unsigned 32-bit integer. Sums and products wrap
modulo 2³². A single process handles up to 1,024 sequential requests.
The host selects and compiles both [WGSL kernels](vello/tile.wgsl).
There is no command for loading code, addressing host memory or
selecting a file. Run `python3 scripts/test_tile_compute.py` after
the build to compare Vulkan results with independent calculations.

## Apple display model

To send Vello output through the [DCP scanout driver](../drivers/#dcp-scanout),
use an initialized AArch64 Astral store, the root of a signed
[t8132 firmware package](../astral/#coprocessor-firmware) and the
directory with the corresponding independent handoff measurements.

~~~sh
bin/vesperglass --dcp-model "$STORE" "$ROOT" "$HANDOFF" --capture panel.png
bin/vesperglass --dcp-model "$STORE" "$ROOT" "$HANDOFF"
~~~

Both the PNG and SDL window read the plane latched by the scripted
display service. The adapter checks padded rows and converts BGRA
back to RGBA. Changing the window size retires all three mappings and
starts a new display epoch. Rendering still uses the host Vulkan device.
The virtual panel cannot establish a hardware refresh rate.

## Constellation

The 28 px top bar shows nine workspaces, the focused surface, a launcher,
the active wallet or origin when it fits, and X-Ray. Click the mark to
see the overview or press **Super+Tab**. Choose an app or workspace with
the pointer, or move the highlight with the arrow keys and press Enter.
The overview uses compositor labels and geometry. It never copies a
client's document into a miniature.

The [compositor](constellation/chrome/src/lib.ves) assigns domain
colors from the registered surface owner. Press F12 to see a cyan
border for native apps, amber for Linux, violet for Lumen and emerald
for Keystone. The overview and top bar use the same mapping. The
Linux frame retains an amber margin when X-Ray is off.

**Super+K** opens the Omni-Palette. Type part of a name to find an app,
enter a Lumen address, or type `> vscan timeout` to prepare a Vesh
pipeline. Preparation only fills an empty prompt. Review it in GlassTerm
and press Enter there to run it. Escape dismisses the palette. If the
host intercepts Super, use Ctrl+Alt for these shortcuts.

[MasonTile](shell/src/lib.ves) assigns panes in a stable order with
four-pixel gutters. Focus changes preserve positions. If there is too
little room for 320×200 panes, the front pane fills the workspace.
Manual dragging suspends tiling on that workspace until you restore it.

## Feedforward tray

Use an [Atelier edit plan](../atelier/#testing-and-reviewing-a-draft)
to stage a change without moving keyboard focus.

~~~sh
bin/vesperglass --image project.ox --cwd work --write --stage change.json
~~~

The amber **Staged** control counts affected files. Click it or press
**F12** to view the exact directory, rights, escaped edits and requested
test results. Page Down advances through a long change. On the final
page **Ctrl+Enter** publishes the entire change as one generation.
**Escape** drops it. Use `--review` to go directly to the review.
An unsaved edit in an affected buffer blocks publication. Other buffers
and incomplete terminal input remain in place.

The [input worker](feedforward/src/lib.ves) binds the proposal to the
focused surface, request, plan label, generation, file count and
directory rights. A clipboard gesture cannot authorize a write. The
compositor checks the full plan identity and requires a scanout of each
page. Resizing starts the review over. The [Vesh lease](../services/vesh/lease/)
settles in LIFO order and Oxbow rejects a changed parent. The Linux
display host and its event queue are part of the trusted path.

## Reshaping views

Open a table in GlassTerm and press **Super+M**. Select a detail
placement or toggle a field. Inline detail stays in the footer. Right
and bottom splits show the selected record, falling back to the footer
in small panes. Canvas uses the entire pane for the record. Enter,
Ctrl+P and X-Ray continue to operate on the selected source column.
The first field stays visible. Tables with more than 16 fields use
the original full-width grid.

Settings last for the session. Use `bin/vesperglass --lens-state views.nml`
to retain them across launches. Each NML1 entry is a 64-bit schema
digest and a 32-bit shape. The file holds no table contents, paths
or credentials. It is user preference data and carries no authority.
[Meridian](src/shell.ves) validates the schema, projection, layout and
detail masks during reshape and again before linking the donated view
pair. A new schema starts with a separate entry. If the available
fields change under a stricter contract the old choice falls back to
the default for that view.

## Inspecting command errors

Enter `vscan β |>> vsort --fieldz=latency_us`. Click the underlined
error or press **F8** to select `--fieldz` in the submitted command.
The selection works across wrapped lines. The input stays untouched.
F8 navigates to the latest linked diagnostic in scrollback.

The terminal matches a [DIAG1 byte span](../services/conduit/) to the
original visible prompt and converts the endpoints to character
positions. A prompt link requires a token from the command source.
Secret-bearing prompts, hidden input and runtime data errors have no
link. Lines printed by a stage cannot create one. A changed scrollback
invalidates a pointer target until the next paint. Evicting the prompt
also retires its link.

### Presenting a Linux window

Create a [display-enabled Crucible lock](../atelier/linux/#capturing-a-linux-window)
for a Tier 2 image that contains the Wayland client. Use the same
project, store and kernel at launch.

~~~sh
bin/vesperglass --linux-window demo/project demo/gui-store demo/bzImage \
  /usr/bin/weston-simple-shm
bin/vesperglass --linux-window demo/project demo/gui-store demo/bzImage \
  /usr/bin/weston-simple-shm --linux-frame 3 --capture weston-desktop.png
~~~

Pass repeated `--linux-arg ARG` options for client arguments. Add
`--app linux` to maximize the window. The capture command waits for
the selected frame (1 through 240, default 1) and a clean exit.

The live window presents one Linux toplevel on the current desktop
through the [private VirtIO port](../aegis/wayland/#streaming-in-direct-qemu).
The title, orange border and F12 identity come from the compositor.
The identity includes the guest architecture and the prefix of the
signed rootfs digest. Neither the guest window title nor its application
ID controls those labels.

| Control | Effect |
| --- | --- |
| Space | Pause or resume frame callbacks |
| Right while paused | Advance one frame |
| 1 or 0 | Use original size or fit to the window |
| F12 | Inspect identity and pause callbacks until leaving X-Ray |
| Enter after exit | Run the granted command again |

VesperGlass acknowledges a visible frame only after scanout. A
discarded resize frame, a hidden window or a failed scanout cannot
release a buffer. Closing the window stops the guest. The process
CPU limits, 300-second session deadline and Wayland request limit
also apply while using the desktop. This direct QEMU path grants
display only by default.

For a live client that needs a keyboard and pointer, opt in at launch.

~~~sh
bin/vesperglass --linux-input --linux-window demo/project demo/gui-store \
  demo/bzImage /usr/bin/wev
~~~

The [seat](../aegis/wayland/#focused-input) starts after the first
successful scanout. It forwards discrete US key presses with Shift or
Control, pointer movement, left clicks and vertical scrolling over
the image. Desktop shortcuts stay local. Use Ctrl+Space to pause and
Ctrl+Right to step while paused. The footer buttons control zoom and
playback. Pause, focus loss, shell panels and X-Ray suspend input and
discard queued events. Captures reject `--linux-input`. The guest has
no system clipboard, network or GPU grant.

### Opening a Linux compiler error in Folio

Start VesperGlass with the [pinned developer tools](../atelier/linux/)
and an Oxbow directory containing the source file.

~~~sh
bin/vesperglass --devbox demo/project demo/linux-store demo/bzImage \
  --image demo/dev.ox --cwd src
~~~

In GlassTerm, use a compiler installed in that Linux image.

~~~text
crucible [@cwd=cwd] exec -- gcc -fsyntax-only "-fdiagnostics-format=json" main.c
~~~

For the first recognized error, **F8** or a click on the underline
opens the file in Folio and selects the affected text. The Linux stage
accepts GCC JSON, Clang SARIF and Rust JSON, including Cargo message
wrappers. It checks byte, Unicode scalar and UTF-16 coordinates against
the actual source and sends the range over the diagnostic lane.

The guest may refer only to files within the directory it received.
The link records fingerprints of the name and file version. Navigation
requires a current read grant, a matching file and a clean editor. A
stale or unrecognized report cannot open another file. Guest diagnostic
messages stay out of the trusted link and history. An error in the
discarded workspace has no committed generation to undo.

## Table results

A command ending in a nonempty Prism table opens a grid. The text
transcript stays available. For example, mount the project below and
enter `prism lsd [@cwd=cwd]` or `vscan fn < evening.ves` in Conduit.

Use the arrow keys, wheel, Page Up, Page Down, Home or End to move.
Click a cell or navigate to it to select its text for X-Ray. Enter or
a click on a column header cycles through ascending order, descending
order and the original stream order. Press Esc to return to the prompt
and Ctrl+G to reopen the table. Typing starts a new line. Submitting
another command or clearing the transcript releases the old result.

[GlassTerm](../scripts/glass_table.py) keeps the last complete result
in [sealed Conduit mappings](../services/conduit/). The background
[Prism sorter](../prism/order/) orders keys and original row numbers.
Text keys use the dictionary entries from their own page. Equal keys
retain source order in either direction. The viewer holds up to 64 pages,
131,072 rows and 8 MiB of tiles and dictionaries. Larger results use
the ordinary text scrollback. No partial grid is presented.

### Plotting numeric columns

Move to a numeric column and press **Ctrl+P**. For instance, run
`vscan fn < evening.ves` in the mounted example below and select
`length`. GlassTerm plots the values in the current row order.
The horizontal axis is the row number. Click a point or use the
arrow keys, Home and End to inspect individual values. The amber
cursor marks the selected sample. Esc or Ctrl+P returns to the grid.
Enter orders the column and returns to the grid. Text columns cannot
be plotted as numeric dictionary identifiers.

Drag vertically across the plot to select an inclusive band of values.
The footer shows the exact integer endpoints, including on dense plots.
Press **Ctrl+Enter** to prepare a `vrel` stage in an empty prompt.
The [Vesper inverse transform](../services/conduit/plot/src/lib.ves)
uses the same integer scale as the plot. A band from 325 through 387 on
`latency_us` produces `|>> vrel --field=@latency_us --ge=325 --lt=388`.
At the maximum unsigned value only the lower bound is needed.

Preparation checks the new pipeline's arguments, source and schema. It
works on one visible read-only pipeline, preserving any input redirection.
Hidden prompts and multi-command scripts cannot be reused. Press Enter
to read the source again or **Esc** while brushing to clear the band.

For more than 160 rows, the shaded ranges preserve the smallest and
largest values in each interval and the line connects its final sample.
Clicking selects that final sample. Arrow keys can still inspect every
value within the range. The [TIL1 producer](../services/conduit/#vector-plots)
and the sorter run one at a time on the background worker. Both borrow
the same sealed result pages, including through cancellation. The UI
draws the checked line, rectangle and ellipse records inside a fixed
clip. Plotting never reruns the command or changes the table.

## Sharing a live plot

With a plot visible in GlassTerm, press **F12** and drag from its
surface onto Folio or Lumen. Press **Esc**. The destination's lower
pane shows the same chart. Click in either plot to move their shared
cursor. The selected value band stays in sync too. Press F11 if the
pane is too small. Click the **×** on the live plot strip to detach.

The [compositor](../scripts/glass_share.py) uses a nested Flatland donor
and holder pair. It borrows the existing TIL1 paths and sealed source.
Neither the destination application nor a web page receives the table,
the command or a directory capability. These links live in the current
session only. Saving a document writes its text. Closing the source,
replacing the result, sorting, changing the selected column or moving
to a different document or page ends the link. Minimizing the source
keeps the live plot available.

## Sharing a folder

Tile [Cartograph](../cartograph/) next to GlassTerm or Lumen.
Select a folder, press **F12**, then drag from the Cartograph surface
to the other window. The compositor checks the selection revision and
the current inode before handing over a read-only child directory.
Press **Esc** to exit X-Ray.

* In GlassTerm the first drop prepares `lsd [@cwd=drop1]`. Press Enter
  to list the folder or use `drop1` in another Vesh command. Pending
  input, busy prompts and sessions without lookup and read rights
  refuse a drop.
* In Lumen the first drop prepares `oxbow+drop1:` in the location
  field. Press Enter to list relative addresses. Enter an address such
  as `oxbow+drop1:notes%20and%20ideas.html` to read a file. Pages cannot
  follow links into a folder grant. An existing navigation or unfinished
  address blocks delivery.

Each application has eight named slots for the session. The new
bindings cannot write or escape the child directory. Other grants,
including an explicitly supplied `--cwd`, remain as they were.
**Ctrl+Shift+C** and **Ctrl+Shift+V** transfer only the selected name.

## Working with files

Folio starts with an editable copy of [evening.ves](../examples/evening/src/lib.ves).
Use a new Oxbow image to give the session a writable project directory.

~~~sh
bin/oxbow example.img new
bin/oxbow example.img mkdir project
bin/oxbow example.img put project/evening.ves < examples/evening/src/lib.ves
bin/vesperglass --image example.img --cwd project --write --file evening.ves
~~~

An open tab keeps the original inode, mode and bytes. Save compares them
under the directory pin, keeping a newer on-disk version on conflict.
Save As creates a new file. The current Oxbow mapping holds eight 4 KiB
blocks per file. In-memory Folio trees have a separate size limit. The
collaboration log accepts 8,192 events and 32 MiB of text per checkpoint.
A large read-only SumTree can be streamed independently of that log.

| Input | Action |
| --- | --- |
| F1 | Show desktop shortcuts |
| Ctrl+Tab or Alt+Tab | Switch the front two windows |
| Ctrl+1 through Ctrl+9 | Switch workspace. Add Shift to move the focused window |
| Super+Arrow keys | Focus a neighboring pane |
| Super+H, J, Shift+K, L | Focus left, down, up, right. Super+K opens the palette |
| Super+T | Restore tiled placement on this workspace |
| Super+M | Reshape a supported view |
| F11 or double-click the title bar | Maximize or restore |
| Drag the title bar or lower right corner | Move or resize |
| Click a dock icon | Show or hide the app. The session keeps its document |
| Ctrl+Q | Quit. A modified document requires a second request |
| Tab in Conduit | Complete from the active schema and wallet |
| Ctrl+C in Conduit | Interrupt the foreground job, including while paused |
| Ctrl+Z in Conduit | Pause at a checkpoint or resume the foreground job |
| Ctrl+G in Conduit | Toggle the last table and its transcript |
| Enter on a table | Cycle the sort order for the current column |
| Ctrl+L in Lumen | Select the location. Enter opens an address and Escape stops navigation |
| Alt+Left or Alt+Right in Lumen | Go back or forward |
| Ctrl+R or Ctrl+H in Lumen | Reload or open the local field guide |
| Ctrl+click in Folio | Add a cursor |
| Ctrl+F, Ctrl+O, Ctrl+S, Ctrl+Shift+S | Find, open, save, save as |
| Ctrl+Z, Ctrl+Shift+Z | Undo and redo via new document edits |

## Transferring a selection

Select text. Press F12, then Ctrl+Shift+C. Switch windows and press
Ctrl+Shift+V. A drag between windows while in X-Ray makes a one-use
transfer too. Escape leaves X-Ray. No system clipboard is read.
Conduit accepts only one printable line and never submits a pasted command.
The receiver gets a new WorkspaceDoc containing only the selected text.
A changed selection or a revoked surface invalidates an outstanding offer.

For an interactive Linux window, use Ctrl+Shift+V in X-Ray and press
Escape while that window is still focused. Switching away before leaving
X-Ray cancels the transfer. Linux receives a [single Wayland selection](../aegis/wayland/#one-use-selection)
of up to 4096 UTF-8 bytes without NUL. Use the client's paste shortcut
if it needs one. Glass never types the text into the client. A Linux
window cannot accept a drag, a directory or a live plot, or offer data
to a host application.

The hosted trusted path includes SDL, the OS event queue and the Python
adapter. The Vesper seat checks the current focus, source revision and
gesture sequence. Hardware-routed attention and protected GPU memory
require a native display and input driver. SDL advertises a single primary
plane. The separate Vesper overlay selector is tested with explicit
alignment, opacity and occlusion masks.

## Frame lifetime

Vesper checks surface links and hit testing, reconciles typed views, and
culls off-screen vector paths. A Vello compute device rasterizes the
result. The virtual KMS worker retains one scanout buffer until the next
presentation and tracks three donated buffers. The host acknowledges
each read-only borrow after SDL copies it. A slow renderer coalesces
changes. The 120 Hz clock is a scheduling period, with no throughput
guarantee for the host graphics stack.

~~~sh
sh scripts/test-glass.sh
sh scripts/test-folio.sh
sh scripts/test-documents.sh
~~~

### Decoded images

`Scene.image` accepts an immutable NDF1 frame. The [Vesper reader](../lumen/media/src/lib.ves)
checks the big-endian magic, little-endian width and height, RGBA8 format
1 and zero flags. Rows are tightly packed with straight alpha. Each side
is at most 2048 pixels and a frame has at most 1,048,576 pixels.

NVG1 operation 14 carries a destination rectangle in Q8, a byte count
and a complete NDF1 record in the ordered label and image stream. The
Vello process validates the record again before drawing. Images share
a 4 MiB plus 16 byte limit per scene, separate from the 256 KiB text
budget. A clipped image still consumes its bytes, so the following
label or image starts at the same offset on both sides.

### Positioned glyphs

The trusted frame host can pass shaped glyphs from the display's three
fixed faces to Vello. NVG1 operations 15 through 17 select the face. The
row carries the Q8 origin, baseline and em size, a zero word, a glyph
count and three zero words. Each glyph consumes a little-endian u32 ID
and two signed Q8 pixel offsets from the origin and baseline. Positive Y
points down. No font tables or shaping programs travel in this stream.

The encoder and display process bound a run to 16,384 glyphs and a
frame to 65,536. Vello checks every ID against the selected face before
submitting a frame. Layers charge one unit per glyph against their local
text allowance. Image, label and glyph data retain submission order.
The separate guest display protocol still admits only its existing
subset of commands.

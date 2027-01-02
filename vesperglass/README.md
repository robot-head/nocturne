# VesperGlass

The Linux host runs a desktop with Conduit, Folio and the [Lumen browser](../lumen/).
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
~~~

The capture command creates a new file. It does not open a host window.
The terminal uses the same checked Vesh plan and Conduit lanes as the command
line. Startup runs `prism sysinfo`. Values reflect this session, including the
host account and wallet. A plain launch grants no directory.

## Inspecting command errors

Enter `vscan β |>> vsort --fieldz=latency_us`. Click the underlined
error or press **F8** to select `--fieldz` in the submitted command.
The selection works across wrapped lines. The input stays untouched.
F8 navigates to the latest linked diagnostic in scrollback.

The terminal matches a [DIAG1 byte span](../services/conduit/) to the
original visible prompt and converts the endpoints to character
positions. Only a token from the compiler's command source qualifies.
Secret-bearing prompts, hidden input and runtime data errors have no
link. Lines printed by a stage cannot create one. A changed scrollback
invalidates a pointer target until the next paint. Evicting the prompt
also retires its link.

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

For more than 160 rows, the shaded ranges preserve the smallest and
largest values in each interval and the line connects its final sample.
Clicking selects that final sample. Arrow keys can still inspect every
value within the range. The [TIL1 producer](../services/conduit/#vector-plots)
and the sorter run one at a time on the background worker. Both borrow
the same sealed result pages, including through cancellation. The UI
draws the checked line, rectangle and ellipse records inside a fixed
clip. Plotting never reruns the command or changes the table.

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
| Ctrl+1 through Ctrl+3 | Switch workspace. Add Shift to move the focused window |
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

## Constellation shell and 7-application suite

VesperGlass implements the **Constellation** desktop shell (`vesperglass/constellation`,
`scripts/glass_constellation.py`) and seven first-party applications:

- **Cartograph** (`--cartograph`, `@nocturne/cartograph`): semantic & provenance file explorer with four Meridian overview layouts (Miller columns, 16-lane grid, CoW lineage graph, vector plot), an Oxbow epoch time-slider, live Sculpin `|> vrel` synthesis, and `FsSemisolate` batch-rename staging (`Ctrl+R`).
- **Conduit / GlassTerm** (`@nocturne/conduit`): `Ctrl+T` toggles between native `vesh` and `aegis:crucible-linux` branches; `Ctrl+Shift+P` transcludes a live `TIL1` plot card into Folio.
- **Lumen** (`@nocturne/lumen`): `Ctrl+B` toggles the vertical Origin Capsule Tree with per-origin RAM/Fuel meters; `Ctrl+E` extracts zero-JS page text into a transferable `WorkspaceDoc`.
- **Folio & Atelier** (`@nocturne/folio`): renders live transcluded `ViewHolderCap` plot cards alongside the SumTree editor and Lense panel.
- **Observatory** (`--observatory`, `@nocturne/observatory`): Nucleus 64-slot CDT ring, `IoReap` DMA utilization, Apple M4 (`AGX/SME2`) & Intel `x86_64` + RTX 4090 (`AD102`) telemetry (`Tab`), and Aegis container rollback staging (`R`).
- **Keystone** (`--keystone`, `@nocturne/keystone`): `ConstTime` `ML-KEM-1024`/`ML-DSA-87` keyring with `TelemetryAttr::Redacted` masking (`V`) and Astral A/B boot-generation timeline (`Tab`, `Enter` to stage).
- **Loupe** (`--loupe`, `@nocturne/loupe`): `capability_ceiling = ["Isa"]` zero-copy `NVG1`/`NDF1` document canvas with page stepping (`←`/`→`), zoom (`+`/`-`/`0`), and CRDT ink pins (`P` or click).

Shell controls: `Ctrl+K` (or `Ctrl+Shift+K`) opens the Omni-Palette, `Ctrl+Shift+M` tiles visible windows with `MasonTile`, `Ctrl+Shift+O` toggles Spatial Overview, `Ctrl+Shift+F` inspects staged `FsSemisolate` pills (confirm with `F12` then `Ctrl+Enter`, or rewind with `Esc`), and `F12` renders domain-colored X-Ray halos (Cyan native Vesper, Amber Aegis/Crucible-Linux, Violet Lumen web origin, Emerald Keystone sealed). Launch a pre-tiled workspace with `bin/vesperglass --constellation`.

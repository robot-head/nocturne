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
| Ctrl+C in Conduit | Interrupt the foreground job |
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

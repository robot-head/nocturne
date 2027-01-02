# Cartograph

Open a granted Oxbow directory from the [hosted desktop](../vesperglass/).
With the Vesper and Vello tools installed, try the following from the
repository root.

~~~sh
bin/oxbow atlas.oxbow new --blocks 128
bin/oxbow atlas.oxbow mkdir work
bin/oxbow atlas.oxbow mkdir work/src
bin/oxbow atlas.oxbow put work/evening.ves < examples/evening/src/lib.ves
bin/oxbow atlas.oxbow reflink work/evening.ves work/draft.ves
bin/vesperglass --app cartograph --image atlas.oxbow --cwd work
~~~

- **Enter** or a double click opens a directory or asks Folio to open
  a UTF-8 file with its own wallet. **Backspace** moves up within the
  grant. A replaced inode or a dirty editor stops the handoff.
- **Tab** cycles through directory columns, the 16-lane Prism grid and
  the lineage graph. Gold edges link the selected file to entries
  sharing at least one physical page within this directory. Counts
  include peers hidden by the filter. Copying equal bytes into an
  independent allocation creates no edge.
- **Ctrl+R** refreshes the current directory. **[** and **]** or the dots
  on the timeline move between the last eight observed generations of
  this directory. Live observations refresh after Oxbow changes. History
  holds names, metadata and relationships only. Opening entries and
  preparing pipelines require the live view.
- Click a numeric header to sort. Drag the threshold control or press
  **Ctrl+F**, type a minimum and press Enter. **Escape** clears it.
  **Super+M** changes the layout and projection. Size and path stay
  visible. **Ctrl+Enter** puts a checked `lsd |>> vrel |>> vsort` pipeline
  with the same path, filter, order and projection in an empty GlassTerm
  prompt. Inspect it and press Enter there to read the directory again.

## Preview a batch rename

Open the image with `--write --unlink` as well as the directory grant.
Filter the directory, press **F2** or **Ctrl+Shift+R**, enter a prefix
such as `release-` and press Enter. Every matching file, including
offscreen rows, is staged in a private Oxbow layer. Folders and their
contents stay in place. A slash, a filename longer than 40 UTF-8 bytes
or a collision with an unrelated entry blocks the entire batch.

Open the [feedforward tray](../vesperglass/#feedforward-tray) with
**F12**. Check each old name, new name and inode. **Ctrl+Enter**
publishes one generation after every page has been presented.
**Escape** discards the layer. A concurrent write invalidates the draft.
Folio follows the same open file across a move, retaining its document
and selection. Save any pending edits before staging a move.

The [Vesper package](src/lib.ves) computes adjacency and generates
the typed stage suffix without filesystem or shell privileges. The
[adapter](../scripts/cartograph.py) resolves the directory under a
pinned grant, joins the descriptors to the same immutable root and
checks the generated command with Vesh. The [tests](../scripts/test_cartograph.py)
run those commands and compare the returned rows with the displayed order.

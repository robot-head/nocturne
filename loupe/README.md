# Loupe

Open a single file with the [hosted desktop](../vesperglass/).

~~~sh
bin/vesperglass --loupe nocturne.pdf
bin/vesperglass --loupe nocturne.pdf --ink review.nwdoc
bin/vesperglass --loupe frame.ndf1 --capture frame.png
~~~

Cartograph also opens files ending in `.pdf`, `.ndf`, `.ndf1`,
`.webp` or `.obu` through the selected Oxbow inode. A folder grant
does not pass to the viewer. The explicit host file option works for
documents larger than Oxbow's current 32 KiB file limit.

| Control | Action |
| --- | --- |
| Left / Right or Page Up / Down | Previous or next page |
| Home / End | First or last page |
| + / − / 0 | Zoom in, out or fit the page |
| Up / Down and H / L | Pan vertically or horizontally while zoomed |
| P, then click | Toggle pin placement, then mark a spot |
| C | Cycle through four ink colors |
| Click a pin, then Delete | Remove the selected mark |
| R | Merge annotations from the shared file |

Pins are normalized to their page and drawn as a separate vector layer.
Without `--ink` the marks live only in the session. With it, each edit
merges the prior file as a WorkspaceDoc branch, validates the result,
and atomically replaces the private sidecar. Use one sidecar per source
digest. The limit is 512 operations, including removals. The source
file is never updated.

## Decoders and limits

* On Linux install Poppler GLib 8, Cairo 2 and libseccomp 2. On Debian
  these packages are `libpoppler-glib8 libcairo2 libseccomp2`. Each page
  is rendered in a fresh, resource-limited process. The worker installs
  its syscall filter before reading the PDF. It cannot open additional
  fonts, fetch external links or launch programs. Use embedded fonts.
  The input limit is 32 MiB and 4,096 pages. Rasterization uses up to
  1,024 pixels on the long edge. Zoom scales that raster.
* WebP and AV1 OBU need [Lumen's media reactor](../lumen/) and its
  proof tools. Run `sh scripts/test-codecs.sh` to build and test the
  Wasm module. The viewer displays a single frame.
* The Vesper package's only declared ceiling is `Isa`. It checks the
  NDF1 frame, page count and pin projections. The host adapter uses the
  original NDF1 bytes until Vello packs NVG1. It still copies bytes
  across process boundaries and when building the final command batch.
  Poppler and Cairo are host libraries outside the Vesper proof boundary.
* The device budget is shared across windows. At most 4 MiB of RGBA8
  pixels plus one 16-byte header and 65,536 positioned glyphs fit in
  one submission. When two images cannot fit, focus the window to show
  it. That initial click changes focus only.

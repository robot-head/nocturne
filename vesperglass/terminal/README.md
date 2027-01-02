# Guest display

Run `bin/nocturne run riscv64 --display --keyboard` from the repository
root. The same options work on AArch64 and x86-64. Type in QEMU with
a US layout or in the launching terminal. Try `prism sysinfo`,
`frame put "evening star"` and
`prism vscan e`. Use `exit` to shut down. See the
[session guide](../../services/vesh/console/) for captures and disk grants.

The initial user task paints the [QEMU RAM framebuffer](../../nucleus/display/)
directly. Its Vesper renderer keeps a 96×25 grid of 8×16 cells on the left
and a 128×128 [emblem](../../brand/nocturne.svg), architecture and Oxbow
access label on the right. Only the initial task maps the two MiB surface
at 0x800000. The kernel's disk response selects the label. A separate
`GET  1 origin` indicator appears only with an active network grant.
Use `prism net-cap` to inspect that origin. The search worker has its
own translation root and receives no display mapping or broker.

[The adapter](monitor.c) passes fixed-size ABI views to [the renderer](src/lib.ves)
and mirrors the shell's output bytes before writing them to the serial
device. It replays the same splash as the kernel and clears the screen on
retirement. Supervisor diagnostics stay on serial. Text uses printable
ASCII, CR, LF, backspace and tabs, with deferred wrap at column 96.
Rendering uses a software surface. The [hosted desktop](../) is a separate
application.

With `--keyboard`, [VirtIO input](../../drivers/keyboard/) supplies one
byte at a time through the existing console syscall. The supervisor checks
serial first. Both sources edit the same line. Ctrl-C cancels a command
and Ctrl-D at an empty prompt shuts down. The keyboard is optional on
local display builds and present in the Actions display archive.

## Inspect the console

Press **F12** in the QEMU window to open [X-Ray](../../nucleus/display/#f12-inspection).
The Nucleus displays a snapshot of the initial task's frame selector,
mapping, disk and network access alongside a dimmed preview. It discards
other keyboard input until you press F12 again. Try it before and after
`frame unmap`. Run `frame map` to restore access.

Serial input remains active. The preview and labels reflect the time you
pressed F12. Use this only for inspection. Never enter secrets here.

## Folio

Run [`folio`](../../services/vesh/console/#edit-a-frame-in-folio) on
a mapped frame. The [view](src/editor.ves) shows 16 rows, wraps at 86
scalars and highlights the caret. A plus sign in the margin indicates a
continuation. Tabs appear as `>` and the ASCII atlas substitutes `?` for
unsupported glyphs. The frame retains the original UTF-8. The delimiter
warning counts characters without parsing the document.

The [NFE1 snapshot](../../folio/page/) uses at most 4,120 bytes. While
the view owns the cursor, the display ignores serial echoes and rejects
other data panels. Closing clears the view before the prompt returns.
Serial output still includes typed text and line excerpts.

## Lumen

The [guest reader](../../services/vesh/console/#read-a-document-in-lumen)
borrows a [validated NLR1 page](../../lumen/view/src/panel.ves) on the
presentation endpoint. A 24-byte header precedes an optional origin
and up to 16 text rows. The first task supplies the label. The worker
supplies printable cells, a line delimiter and one of six semantic roles.
The [renderer](src/reader.ves) draws within the existing client area.
The document cannot change the origin line, footer or keyboard route.
The panel is ordinary application output and has no trusted input path.

## Scan results

After `frame put "evening star"`, run `vscan e |>> conduit --grid` or
`vscan e |>> conduit --plot`. The [client](../../services/vesh/console/src/results.ves)
packs a 16-lane Prism match tile or a TIL1 series into one stack buffer.
The worker has no access to this buffer. A synchronous call borrows up to
1,536 bytes for one presentation. The [decoder](src/results.ves) checks
the NCD1 envelope, schema, offsets and line numbers or the exact stroke
and marker layout before drawing. An invalid packet leaves the cursor
and all pixels unchanged. The panel scrolls with the surrounding text.

## Verification

`bin/nocturne test` checks all three targets. A private QMP socket captures
the scanout after login, line editing, a worker search and `prism sysinfo`.
The keyboard run types edited commands via QMP key events, exercises both
input sources, checks F12 across unmap and remap, completes a typed
query with Tab, checks cancellation, and exits through the keyboard.
A second session moves the Folio caret, edits a line, inspects an open
draft, checks undo and redo, then applies the page and reads it back.
The test also checks tables and plots against a native build of the same
renderer, deriving packets independently from the expected matches. It
compares every pixel. The [unit suite](../../scripts/test_ramfb_terminal.py)
also checks malformed views, state bounds, wrapping, chrome outside the
scroll area, PNG checksums and output-file protection.

The checked-in 14,320-byte [atlas](data/atlas.bin) contains sixteen RGB
colors, 95 glyph masks and the mark, with two 4-bit samples per byte.
[DejaVu Sans Mono](data/FONT.txt) supplies the glyphs. Normal builds need
no host fonts or font engine. To verify it, run
`python3 scripts/terminal_art.py` with Typst 0.15.1, ImageMagick 7,
freetype-py 2.5.1, FreeType 2.13.2 and the following font file.

```text
54bf827eb99404e8f430c330ad30f063334f637eba0109b6a18d4f566a8e9dd8  DejaVuSansMono.ttf
```

Use `--font PATH` for a different install location. Add `--write` only
when regenerating the asset, then review the result and its expected
digest in the unit suite.

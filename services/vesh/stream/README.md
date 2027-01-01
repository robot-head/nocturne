# Streaming Vesh source operators

A service keeps a zeroed 16-word state across calls. It checks the
page envelope with `open_page`, consumes at most 4096 input bytes
per page, feeds symbol 256 once at EOF and seals the state. Reuse
after the final page or a failed operation is forbidden. Until then
the source, filter and aggregate share the following words.

| Location | Use |
| --- | --- |
| 0–2 | byte position, line breaks, row start or KMP prefix length |
| 3–5 | pending CR, current CSV field, digit present |
| 6–11 | most recent unsigned row |
| 12–13 | saturating count and sum |
| 14–15 | closed marker and reserved word |

A step returns 0 to consume more input, 1 to publish a row or 2 for
a malformed record. Use `tile_row` before the next step to transfer
the row into a 16-lane column tile. All arrays belong to the caller.
The three sources match Prism's line intervals, overlapping UTF-8
literal byte matches and six-column telemetry. The service accepts
a final unterminated row, treats CRLF as one record boundary and
rejects an unsigned field that would overflow. A CR on its own is
retained as text and rejected as a telemetry delimiter.

Run `sh scripts/test-vesh.sh` to exercise partial matches, newline
accounting, tile positions, saturation, malformed records, output
capacity and EOF.

# Folio page editor

This editor works on one [SumTree leaf](../metrics/). It accepts up to
4,096 bytes of valid UTF-8, keeps the caret on a scalar boundary and
uses the scalar column when moving vertically. A short line clips the
caret without losing the desired column. LF starts a new line. Tabs,
combining marks and wide characters each count as one scalar.

The caller retains the original frame while the editor owns a private
copy. Inserting a multibyte scalar changes the page only after receiving
and validating every byte. A 128-entry circular log records inserted or
removed scalars, their original positions and the direction of deletion.
Undo and redo apply the inverse or forward operation. Typing after undo
discards the redo branch.

## Display boundary

An [NFE1 packet](src/view.ves) carries a 24-byte header and a read-only
snapshot. The header holds the packet kind, warning, byte length and
caret, undo and redo depths, reserved bits and revision. A receiver must
validate the geometry and both UTF-8 boundaries. It computes line counts,
columns and delimiter balance from the bytes. A close packet has no text
or history. No packet requests an edit, carries a disk path or selects a
controller.

The [comparison tests](../../scripts/test_folio_page.py) run a native
Vesper build against a scalar-string reference model. Run
`sh scripts/test-folio.sh` for the page and the full hosted editor.

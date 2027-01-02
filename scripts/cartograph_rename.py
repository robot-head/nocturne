"""One private, no-overwrite batch of file moves from a live observation."""
from dataclasses import dataclass
import json
import os

from atelier_review import Staged
from glass_terminal import printable
from oxbow import DIR
from semisolate import Layer
from wallet import DIRECTORY, RO, Right, relative


@dataclass(frozen=True, slots=True)
class Move:
    old: bytes
    new: bytes
    inode: int
    size: int


def moves(model, prefix):
    if not model.live:
        raise ValueError("Return to the live directory to rename files")
    if not prefix or "/" in prefix or printable(prefix) != prefix:
        raise ValueError("Enter a nonempty filename prefix without slashes or controls")
    tag = prefix.encode()
    rows = model.source.batch
    for i in model.order:
        if rows.value(i, "mode") & DIR:
            continue
        old = model.path(i)
        parent, slash, name = old.rpartition(b"/")
        new = parent+slash+tag+name
        if len(tag)+len(name) > 40:
            raise ValueError("A new name would exceed Oxbow's 40-byte limit")
        if relative(new) != new:
            raise ValueError("Noncanonical Oxbow path")
        yield Move(old, new, rows.value(i, "inode"), rows.value(i, "size"))


class Rename(Staged):
    tests = ()
    passed = True

    def __init__(self, model, prefix):
        required = RO | Right.CREATE | Right.UNLINK
        if model.wallet.rights & required != required:
            raise PermissionError("Batch rename needs --write and --unlink")
        grant = model.wallet.project(required, DIRECTORY, required)
        self.moves = tuple(moves(model, prefix))
        if not self.moves:
            raise ValueError("No matching files to rename")
        base = grant._cwd
        self._layer = Layer(base.image)
        try:
            if self._layer.generation != model.source.generation:
                raise OSError("The directory changed. Refresh before renaming.")
            draft = self._layer.delegate(grant)
            if draft.stat(model.source.address or None).inode != model.source.inode:
                raise OSError("The directory was replaced")
            # A prefix strictly lengthens every name. Free the longest
            # names first, so a -> pa and pa -> ppa is a safe chain.
            for item in sorted(self.moves, key=lambda m: -len(m.old)):
                entry = draft.stat(item.old)
                if entry.inode != item.inode or entry.size != item.size or entry.mode & DIR:
                    raise OSError("The selected file changed")
                draft.move(item.old, draft, item.new)
                if draft.stat(item.new).inode != item.inode:
                    raise ValueError("Move changed file identity")
            parent = base.path+b"/"
            expected = {(parent+m.old, parent+m.new, m.size) for m in self.moves}
            changes = self._layer.diff()
            if (len(changes) != len(self.moves)
                    or any(c.action != "move" or c.before != c.after for c in changes)
                    or {(c.old, c.new, c.before) for c in changes} != expected):
                raise ValueError("Unrelated changes in batch")
            body = [(os.fsdecode(m.old), os.fsdecode(m.new), m.inode, m.size) for m in self.moves]
            self.bind(grant, json.dumps(body, ensure_ascii=True).encode(), len(body), label=b"Rename")
        except BaseException:
            self.close()
            raise

    def destination(self, name):
        return next((os.fsdecode(m.new) for m in self.moves if m.old == name), None)

"""Granted directory observations, shared block relationships and typed filters."""
from dataclasses import dataclass
from functools import lru_cache
import json
import os
from struct import Struct

import local_library
from glass_lens import Lens
from glass_terminal import printable
from oxbow import DIR
from prism_columns import Batch
from prism_files import listing
from vesh_plan import Compiler, DIR_ROWS
from wallet import DIRECTORY, RO

PAGES = Struct("<8Q")
WORD = Struct("<Q")
HISTORY = 8


@lru_cache(maxsize=1)
def engine():
    return local_library.load("cartograph", "cartograph", {
        "lineage": ("words", "word_buffer"),
        "sculpt": ("u64", "u64", "u64", "buffer")}, ("vesperglass",))


def suffix(column, threshold, reverse):
    if type(reverse) is not bool:
        raise ValueError("invalid ordering")
    result = bytearray(96)
    n = engine().call("sculpt", column, threshold, int(reverse), result)
    if not 0 < n <= len(result):
        raise ValueError("invalid filter")
    return result[:n].decode("ascii")


def lineage(rows):
    data = bytearray(len(rows)*PAGES.size)
    for i, entry in enumerate(rows):
        # Only local block equality is relevant. A check word alone can
        # match equal bytes in unrelated allocations.
        page = [number | check << 32 for number, check in entry.pages]
        PAGES.pack_into(data, i*PAGES.size, *page, *([0]*(8-len(page))))
    result = bytearray(len(rows)*WORD.size)
    if engine().call("lineage", bytes(data), result) != len(rows)+1:
        raise ValueError("invalid directory page descriptors")
    return tuple(n for n, in WORD.iter_unpack(result))


@dataclass(frozen=True, slots=True)
class Observation:
    generation: int
    inode: int
    address: bytes
    batch: Batch
    peers: tuple[int, ...]
    parents: tuple[bytes, ...]


def observe(wallet, path, expected=None):
    # The lock spans both the listing and the page equality computation.
    # No stale page number can be joined with a later Oxbow generation.
    with wallet._at(path or None, RO, here=True) as (volume, target):
        parent = volume.stat(target)
        if not parent.mode & DIR or expected is not None and parent.inode != expected:
            raise OSError("directory was replaced")
        rows = listing(wallet, path or None, depth=1)
        entries = [volume._current.entries[row["inode"]] for row in rows]
        if any(e.parent != parent.inode for e in entries):
            raise ValueError("entry outside granted directory")
        parents = ()
        if path:
            prefix = path.rpartition(b"/")[0]
            siblings = listing(wallet, prefix or None, depth=1)
            parents = tuple(os.fsencode(r["path"]) for r in siblings if r["mode"] & DIR)
        return Observation(volume.generation, parent.inode, path, Batch.from_rows(DIR_ROWS, rows),
                           lineage(entries), parents)


class Explorer:
    def __init__(self, wallet, preferences):
        self.wallet = wallet.project(wallet.rights & DIRECTORY, DIRECTORY, RO)
        self.lens = Lens(preferences, DIR_ROWS, required=18, modes=7)
        self.history = []
        self.at = 0
        self.column, self.minimum, self.reverse = 1, 0, False
        self.refresh()

    @property
    def source(self):
        return self.history[self.at]

    @property
    def live(self):
        return self.at == len(self.history)-1

    @property
    def field(self):
        return DIR_ROWS.names[self.column]

    def refresh(self, path=None, *, expected=None):
        if path is None:
            path = self.history[-1].address if self.history else b""
            expected = self.history[-1].inode if self.history else None
        fresh = observe(self.wallet, path, expected)
        if not self.history or self.history[-1].address != path:
            self.history.clear()
            self.minimum = 0
        if not self.history or fresh.generation != self.history[-1].generation:
            self.history.append(fresh)
            del self.history[:-HISTORY]
        self.seek(len(self.history)-1)

    def seek(self, index):
        if not 0 <= index < len(self.history):
            raise ValueError("unknown observation")
        self.at = index
        self.filter(self.column, self.minimum, self.reverse)

    def filter(self, column, minimum, reverse):
        if (type(column) is not int or not 0 <= column <= 3 or not self.lens.mask >> column & 1
                or type(minimum) is not int or not 0 <= minimum < 1 << 64 or type(reverse) is not bool):
            raise ValueError("expected a visible numeric field")
        name = DIR_ROWS.names[column]
        batch = self.source.batch.where(name, "ge", minimum)
        self.batch = batch.project(self.lens.columns)
        self.order = sorted(batch.indices(), key=lambda i: batch.value(i, name), reverse=reverse)
        self.column, self.minimum, self.reverse = column, minimum, reverse

    def reshape(self, mode, detail, toggle):
        self.lens.reshape(mode, detail, toggle)
        if self.lens.mask >> self.column & 1:
            self.filter(self.column, self.minimum, self.reverse)
        else:
            self.filter(1, 0, False)

    def path(self, index):
        return os.fsencode(self.source.batch.value(index, "path"))

    def enter(self, index):
        if not self.live or index not in self.order:
            raise ValueError("select a current directory")
        row = self.source.batch.row(index)
        if not row["mode"] & DIR:
            return False
        self.refresh(self.path(index), expected=row["inode"])
        return True

    def parent(self):
        self.refresh(self.source.address.rpartition(b"/")[0])

    def directory(self, index):
        if index not in self.order or not self.source.batch.value(index, "mode") & DIR:
            return None
        if not self.live:
            raise PermissionError("Cannot share a historical directory")
        path = self.path(index)
        with self.wallet._at(path, RO) as (volume, target):
            if volume.generation != self.source.generation:
                raise OSError("Directory view changed. Select the folder again.")
            with volume.pinned(target, self.source.batch.value(index, "inode")):
                return self.wallet.subdir(path, RO)

    def pipeline(self):
        if not self.live:
            raise ValueError("return to the current observation before preparing a command")
        line = "lsd [@cwd=cwd]"
        if self.source.address:
            path = self.source.address.decode("utf-8")
            if printable(path) != path:
                raise ValueError("directory cannot be represented on a single Vesh line")
            line += " path"+json.dumps(path, ensure_ascii=False)
        line += suffix(self.column, self.minimum, self.reverse)
        if self.lens.columns != DIR_ROWS.names:
            line += ' |>> vrel --project="'+",".join(self.lens.columns)+'"'
        # Resolve the generated command with the same capability and
        # schema rules as the terminal. It has exactly one read-only pipe.
        pipeline, = Compiler(self.wallet).compile(line).body
        if (pipeline.stages[0].args != ({"arg_path": path} if self.source.address else {})
                or tuple(s.name for s in pipeline.stages) !=
                (("lsd", "vrel", "vsort") if self.lens.columns == DIR_ROWS.names else
                 ("lsd", "vrel", "vsort", "vrel")) or pipeline.output != self.batch.layout):
            raise ValueError("directory pipeline changed its schema")
        return line

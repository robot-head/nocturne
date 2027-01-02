"""GlassTerm owns one bounded view of the last complete Conduit result."""
from bisect import bisect_right
from contextlib import ExitStack
from dataclasses import replace
from sys import getsizeof

from prism_order import PAIR, engine
from prism_stream import Terminal
from vesh_plan import BYTES


MAX_PAGES = 64
MAX_BYTES = 8 << 20
MAX_ROWS = 131072


class Table:
    """Sealed tiled pages and page-local dictionaries. Only ordinals move."""

    def __init__(self, layout):
        self.layout = layout
        self.pages = []
        self.ends = []
        self.leases = ExitStack()
        self.size = self.count = 0
        self.order = range(0)
        self.sorted_by = self.pending = None
        self.chart = None
        self.command = None
        self.closed = False

    def append(self, lane, frame, batch):
        if (self.closed or self.pending or batch.layout != self.layout
                or batch.storage != self.layout or batch.data is not frame.data
                or batch.count != frame.descriptor.rows or self.layout.schema != frame.descriptor.schema):
            raise ValueError("invalid table append")
        charge = frame.descriptor.size
        for words in batch.labels:
            charge += getsizeof(words)+sum(map(getsizeof, words))
        if (self.count+batch.count > MAX_ROWS or self.size+charge > MAX_BYTES
                or len(self.pages) == MAX_PAGES):
            return False
        held = self.leases.enter_context(lane.retain_table(frame))
        self.pages.append(replace(batch, data=held.data))
        self.size += charge
        self.count += batch.count
        self.ends.append(self.count)
        self.order = range(self.count)
        return True

    def value(self, row, column):
        if self.closed or not 0 <= row < self.count or not 0 <= column < len(self.layout.names):
            raise IndexError("cell outside retained table")
        return self._read(row, column)

    def _read(self, row, column):
        ordinal = self.order[row]
        page = bisect_right(self.ends, ordinal)
        start = self.ends[page-1] if page else 0
        return self.pages[page].value(ordinal-start, self.layout.names[column])

    def _rank(self, column, reverse):
        # The same word can have different IDs in different pages. Compare
        # ranks of dictionary strings, never their producer-local ordinals.
        name = self.layout.names[column]
        ranks = None
        if name in self.layout.text:
            words = {s for page in self.pages for s in page.labels[column]}
            ranks = {s: i for i, s in enumerate(sorted(words))}
        keys = bytearray(self.count * PAIR.size)
        ordinal = 0
        for page in self.pages:
            for row in range(page.count):
                key = page.value(row, name)
                PAIR.pack_into(keys, ordinal*PAIR.size, ranks[key] if ranks is not None else key, ordinal)
                ordinal += 1
        if not engine().call("sort", keys, int(reverse)):
            raise ValueError("Prism rejected the table keys")
        return tuple(index for _, index in PAIR.iter_unpack(keys))

    def sort(self, worker, column):
        if self.closed or self.pending or not 0 <= column < len(self.layout.names):
            return False
        self.chart = None
        if self.sorted_by == (column, True):
            self.order = range(self.count)
            self.sorted_by = None
        else:
            target = column, self.sorted_by == (column, False)
            self.pending = (target, worker.submit(self._rank, *target))
        return True

    def plot(self, worker, column):
        if (self.closed or self.pending or not 0 <= column < len(self.layout.names)
                or self.layout.names[column] in self.layout.text):
            return False
        if self.chart is None or self.chart.column != column:
            from glass_plot import render
            # Sorting and plotting take the same exclusive job slot. Both
            # the ordinal vector and the borrowed pages stay stable.
            values = (self._read(i, column) for i in range(self.count))
            self.chart = None
            self.pending = (None, worker.submit(render, column, values))
        return True

    def poll(self):
        if not self.pending or not self.pending[1].done():
            return False
        (target, ready), self.pending = self.pending, None
        if target is None:
            self.chart = ready.result()
        else:
            self.order = ready.result()
            self.sorted_by = target
        return True

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.chart = None
        # A hidden table can be retired while a sort or plot is in flight.
        # Keep every page mapped until the worker has stopped borrowing it.
        if self.pending:
            task = self.pending[1]
            self.pending = None
            task.cancel()
            task.add_done_callback(lambda _: self.leases.close())
        else:
            self.leases.close()


class GlassTerminal(Terminal):
    """Preserve text scrollback and offer a view only of a whole table."""
    def __init__(self, lane, output, errors):
        super().__init__(lane, output, errors)
        self.table = None

    def take(self):
        previous, self.table = self.table, None
        return previous

    def clear(self):
        if self.table is not None:
            self.take().close()

    def __call__(self, stream):
        self.clear()
        if stream.layout != BYTES:
            self.table = Table(stream.layout)
        try:
            super().__call__(stream)
        except BaseException:
            self.clear()
            raise
        if self.table is not None and not self.table.count:
            self.clear()

    def _render(self, frame, batch):
        if self.table is not None:
            try:
                if not self.table.append(self.lane, frame, batch):
                    self.clear()
            except OSError:
                # A second mapping is optional. Preserve the validated text
                # stream even when descriptors or address space run out.
                self.clear()
        super()._render(frame, batch)

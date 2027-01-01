"""Stable external ordering of Conduit page references with Vesper kernels."""
from collections import OrderedDict, deque
from contextlib import ExitStack
from dataclasses import dataclass
from functools import lru_cache
from itertools import islice
import json
from struct import Struct
import tempfile

import local_library
from prism_columns import Batch, full

PAIR = Struct("<QQ")
INDEX = Struct("<Q")
ROW_BITS = 17
LANE_MASK = (1 << ROW_BITS)-1
ROW_CACHE = 8 << 20
EXPORTS = {"sort": ("word_buffer", "u64"), "compete": ("words", "u64", "u64", "word_buffer")}


@lru_cache(maxsize=1)
def engine():
    return local_library.load("prism/order/bridge", "ordering", EXPORTS, ("prism/order",))


def packed(layout, rows):
    """Bound transient Python rows as well as the resulting tiled page."""
    rows = iter(rows)
    size = min(4096, layout.capacity())
    while chunk := list(islice(rows, size)):
        yield Batch.from_rows(layout, chunk)


@dataclass(frozen=True)
class Page:
    storage: object
    rows: int
    offset: int
    length: int
    labels: int


def _read(file, start, length):
    file.seek(start)
    data = file.read(length)
    if len(data) != length:
        raise OSError("truncated sort scratch")
    return data


class Pages:
    """Persist tiles in their original layout. Spill only after the cache fills."""

    def __init__(self, layout, stack):
        self.layout = layout
        self.stack = stack
        self.file = None
        self.index = []
        self.cache = OrderedDict()
        self.size = 0

    def _cache(self, key, batch, charge):
        if charge > ROW_CACHE:
            return
        while self.size+charge > ROW_CACHE:
            _, (_, removed) = self.cache.popitem(last=False)
            self.size -= removed
        self.cache[key] = (batch, charge)
        self.size += charge

    def _store(self, batch, labels):
        file = self.file
        file.seek(0, 2)
        item = Page(batch.storage, batch.count, file.tell(), len(batch.data), len(labels))
        file.write(batch.data)
        file.write(labels)
        return item

    @staticmethod
    def _labels(batch):
        return json.dumps(batch.labels, ensure_ascii=True, separators=(",", ":")).encode()

    def append(self, source):
        if self.layout != source.layout or source.count > 1 << ROW_BITS:
            raise ValueError("sort input layout changed")
        number = len(self.index)
        if number >= 1 << (64-ROW_BITS):
            raise OverflowError("source ordinal exhausted")
        # A lease may end as soon as the upstream iterator advances.
        batch = Batch(source.storage, bytes(source.data), source.count, full(source.count),
                      source.labels, source.layout)
        labels = self._labels(batch)
        charge = len(batch.data)+len(labels)
        if self.file is None and self.size+charge > ROW_CACHE:
            self.file = self.stack.enter_context(tempfile.TemporaryFile())
            for key, (old, _) in self.cache.items():
                self.index[key] = self._store(old, self._labels(old))
        self.index.append(self._store(batch, labels) if self.file else None)
        self._cache(number, batch, charge)
        return number

    def row(self, ordinal):
        key, lane = ordinal >> ROW_BITS, ordinal & LANE_MASK
        if key in self.cache:
            self.cache.move_to_end(key)
            batch = self.cache[key][0]
        else:
            desc = self.index[key]
            data = _read(self.file, desc.offset, desc.length)
            labels = _read(self.file, desc.offset+desc.length, desc.labels)
            batch = Batch(desc.storage, data, desc.rows, full(desc.rows),
                          tuple(map(tuple, json.loads(labels))), self.layout)
            self._cache(key, batch, desc.length+desc.labels)
        return batch.row(lane)


@dataclass(frozen=True)
class Run:
    start: int
    end: int
    reverse: bool


def _spill(file, pairs, reverse):
    if not engine().call("sort", pairs, int(reverse)):
        raise ValueError("invalid sort run")
    start = file.tell()
    file.write(pairs)
    return Run(start, file.tell(), reverse)


def tournament(file, runs, reverse, page, checkpoint):
    """Yield (key, original ordinal). Refill before continuing a drained run."""
    if any(run.reverse != reverse or run.start >= run.end or (run.end-run.start) % 16
           for run in runs):
        raise ValueError("mixed order or invalid run")
    current = list(runs)
    while current:
        if checkpoint:
            checkpoint()
        if len(current) == 1:
            last, = current
            for offset in range(last.start, last.end, page*16):
                if checkpoint:
                    checkpoint()
                yield from PAIR.iter_unpack(_read(file, offset, min(page*16, last.end-offset)))
            return
        stride = 16*(page+1)
        heads = bytearray(stride*len(current))
        for i, run in enumerate(current):
            n = min(page, (run.end-run.start)//16)
            base = i*stride
            PAIR.pack_into(heads, base, n, 1+int(reverse))
            heads[base+16:base+16+16*n] = _read(file, run.start, n*16)
        choices = bytearray(8*min(65536, len(current)*page))
        n = engine().call("compete", bytes(heads), page, int(reverse), choices)
        if not 1 <= n <= len(choices)//8:
            raise ValueError("invalid tournament result")
        used = [0]*len(current)
        for i in range(n):
            winner, = INDEX.unpack_from(choices, i*8)
            if winner >= len(current) or used[winner] >= PAIR.unpack_from(heads, winner*stride)[0]:
                raise ValueError("run exhausted before the next refill")
            yield PAIR.unpack_from(heads, winner*stride+16*(1+used[winner]))
            used[winner] += 1
        current = [Run(r.start+16*count, r.end, reverse) for r, count in zip(current, used)
                   if r.start+16*count < r.end]


def _collapse(file, runs, reverse, fan_in, page, checkpoint, stack):
    while len(runs) > fan_in:
        following = stack.enter_context(tempfile.TemporaryFile())
        merged = []
        for i in range(0, len(runs), fan_in):
            offset = following.tell()
            for pair in tournament(file, runs[i:i+fan_in], reverse, page, checkpoint):
                following.write(PAIR.pack(*pair))
            merged.append(Run(offset, following.tell(), reverse))
        file.close()
        runs, file = merged, following
    yield from tournament(file, runs, reverse, page, checkpoint)


def order(layout, batches, by, *, reverse=False, run_size=131072, fan_in=16,
          page=512, limit=None, checkpoint=None):
    """Fast path keeps small tables in place. The spill store has no public name."""
    if (by not in layout.names or by in layout.text or not 1 <= run_size <= 2097152
            or not 2 <= fan_in <= 64 or not 1 <= page <= 4096):
        raise ValueError("invalid unsigned sort field or working set")
    with ExitStack() as stack:
        pages = Pages(layout, stack)
        keys = bytearray()
        file = None
        runs = []
        for batch in batches:
            if checkpoint:
                checkpoint()
            if not len(batch):
                continue
            number = pages.append(batch)
            for i in batch.indices():
                if len(keys) == run_size*PAIR.size:
                    if file is None:
                        file = stack.enter_context(tempfile.TemporaryFile())
                    runs.append(_spill(file, keys, reverse))
                    keys.clear()
                keys += PAIR.pack(batch.value(i, by), (number << ROW_BITS)+i)
        if not keys:
            return
        if file is None:
            if not engine().call("sort", keys, int(reverse)):
                raise ValueError("invalid sort keys")
            ranked = PAIR.iter_unpack(keys)
        else:
            runs.append(_spill(file, keys, reverse))
            keys.clear()
            ranked = _collapse(file, runs, reverse, fan_in, page, checkpoint, stack)
        if limit is not None:
            ranked = islice(ranked, limit)
        yield from packed(layout, (pages.row(index) for _, index in ranked))


def top(layout, batches, args, checkpoint=None):
    limit = args.get("limit", 10)
    if "by" in args:
        yield from order(layout, batches, args["by"], reverse=not args.get("tail"), limit=limit,
                         checkpoint=checkpoint)
    else:
        rows = (row for batch in batches for row in batch.rows())
        chosen = deque(rows, maxlen=limit) if args.get("tail") else islice(rows, limit)
        yield from packed(layout, chosen)

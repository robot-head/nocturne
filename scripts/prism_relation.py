"""Plan field references before execution. Run joins, masks and aggregates on native views."""
from dataclasses import dataclass
from functools import lru_cache
import struct

import local_library
from prism_columns import Batch, Layout, MAX, OPS
from prism_order import packed
from prism_schema import CliDiag

GROUPS = 65536
BUCKET = struct.Struct("<QQQQ")
WORD = struct.Struct("<Q")
EXPORTS = {
    "group": ("words", "u64", "u64", "u64", "bytes", "words", "word_buffer"),
    "index": ("words", "word_buffer", "word_buffer"),
    "probe": ("words", "words", "word_buffer"),
}


@lru_cache(maxsize=1)
def engine():
    return local_library.load("prism/relation", "relation", EXPORTS)


@dataclass(frozen=True)
class Pair:
    left: Layout
    right: Layout


def _fields(text):
    return tuple(x.strip().removeprefix("@") for x in text.split(","))


def _merged(inputs, on):
    a, b = inputs.left, inputs.right
    if on not in a.names or on not in b.names or (on in a.text) != (on in b.text):
        raise ValueError("join needs a common typed field")
    mapping = {k: "right_"+k if k in a.names else k for k in b.names if k != on}
    strings = a.text.union(v for k, v in mapping.items() if k in b.text)
    return Layout(a.names+tuple(mapping.values()), strings), mapping


def plan(source, args, offset=0):
    try:
        if isinstance(source, Pair):
            if "join" not in args:
                raise ValueError("paired inputs require a join key")
            source, _ = _merged(source, args["join"])
        elif not isinstance(source, Layout) or "join" in args:
            raise ValueError("join takes two tables, other operations take one")
        if bool(set(OPS).intersection(args)) != ("field" in args):
            raise ValueError("each predicate needs a field and a comparison")
        for op in ("sum", "field"):
            if op in args and (args[op] not in source.names or args[op] in source.text):
                raise ValueError("expected a visible unsigned field")
        aggregate = tuple(k for k in ("count", "sum") if k in args)
        if "project" in args and (aggregate or "group" in args):
            raise ValueError("use a following stage to project an aggregate")
        if "group" in args:
            grouped = source.projection((args["group"],))
            return Layout(grouped.names+aggregate, grouped.text)
        if aggregate:
            return Layout(aggregate)
        if "project" in args:
            return source.projection(_fields(args["project"]))
        return source
    except ValueError as e:
        raise CliDiag("E_SCHEMA", offset, str(e)) from None


def _keys(rows, name, text, symbols, insert):
    words = bytearray(8*len(rows))
    for i, row in enumerate(rows):
        v = row[name]
        if text:
            if insert:
                v = symbols.setdefault(v, len(symbols))
            else:
                v = symbols.get(v, MAX)
        WORD.pack_into(words, i*8, v)
    return bytes(words)


def join(layouts, inputs, on, checkpoint=None):
    """Inner equijoin. The right side is bounded. The left side can stream."""
    layout, mapping = _merged(layouts, on)
    left, right = inputs
    rows = []
    for b in right:
        if checkpoint:
            checkpoint()
        if len(rows)+len(b) > GROUPS:
            raise CliDiag("E_LIMIT", 0, "join build exceeds 65536 rows")
        rows.extend(b.rows())
    if not rows:
        return
    symbols = {}
    text = on in layouts.right.text
    keys = _keys(rows, on, text, symbols, True)
    links = bytearray(len(keys))
    slots = 2 << (len(rows)-1).bit_length()
    table = bytearray(8+slots*BUCKET.size)
    if not engine().call("index", keys, links, table):
        raise CliDiag("E_WIRE_CORRUPT", 0, "rejected join index")
    table = bytes(table)

    def combined():
        for batch in left:
            if checkpoint:
                checkpoint()
            rows_left = list(batch.rows())
            queries = _keys(rows_left, on, text, symbols, False)
            heads = bytearray(len(queries))
            if not engine().call("probe", queries, table, heads):
                raise CliDiag("E_WIRE_CORRUPT", 0, "invalid join probe")
            for row, (head,) in zip(rows_left, WORD.iter_unpack(heads), strict=True):
                while head:
                    if head > len(rows):
                        raise CliDiag("E_WIRE_CORRUPT", 0, "invalid join row")
                    match = rows[head-1]
                    yield row | {dst: match[src] for src, dst in mapping.items()}
                    link, = WORD.unpack_from(links, (head-1)*8)
                    if link and link <= head:
                        raise CliDiag("E_WIRE_CORRUPT", 0, "join cycle")
                    head = link

    yield from packed(layout, combined())


def _grouped(batches, layout, args):
    name = args["group"]
    words = bytearray(8+2*GROUPS*BUCKET.size)
    symbols = {}
    for batch in batches:
        pos = batch.storage.names.index(name)
        ids = bytearray()
        if name in layout.text:
            active = {batch.value(i, name) for i in batch.indices()}
            for label in batch.labels[pos]:
                code = symbols.setdefault(label, len(symbols)) if label in active else 0
                ids.extend(WORD.pack(code))
        values = batch._hot(args["sum"])+1 if "sum" in args else 0
        if not engine().call("group", batch.data, batch.count, pos, values, batch.masks,
                             bytes(ids), words):
            raise CliDiag("E_LIMIT", 0, "invalid table or more than 65536 groups")
    labels = tuple(symbols)
    buckets = [None]*WORD.unpack_from(words)[0]
    for k, count, total, ordinal in BUCKET.iter_unpack(memoryview(words)[8:]):
        if count:
            result = {name: labels[k] if name in layout.text else k}
            if "count" in args:
                result["count"] = count
            if "sum" in args:
                result["sum"] = total
            buckets[ordinal-1] = result
    yield from packed(layout, buckets)


def relate(source, items, args, checkpoint=None):
    layout = plan(source, args)
    if isinstance(source, Pair):
        items = join(source, items, args["join"], checkpoint)

    def selected():
        for batch in items:
            if checkpoint:
                checkpoint()
            for op in OPS:
                if op in args:
                    batch = batch.where(args["field"], op, args[op])
            if len(batch):
                yield batch

    if "group" in args:
        yield from _grouped(selected(), layout, args)
    elif "sum" in args or "count" in args:
        count = total = 0
        for b in selected():
            n, subtotal = b.summary(args["sum"]) if "sum" in args else (len(b), 0)
            count = min(MAX, count+n)
            total = min(MAX, total+subtotal)
        summary = {"count": count, "sum": total}
        yield Batch.from_rows(layout, [{name: summary[name] for name in layout.names}])
    else:
        for b in selected():
            yield b.project(layout.names) if b.layout != layout else b

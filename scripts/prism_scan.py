"""Ordered parallel adapters for borrowed vscan windows and telemetry tiles."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from itertools import islice
import struct

import local_library
from prism_columns import Batch, Layout, full
from prism_schema import CliDiag

MATCH = Layout(("offset", "length", "line"))
METRICS = Layout(("timestamp_us", "service_id", "latency_us", "status_code", "trace_span_id",
                  "route_hash"))
EXPORTS = {"locate": ("bytes", "bytes", "u64", "u64", "word_buffer"),
           "telemetry": ("bytes", "word_buffer")}
WINDOW = 65536


@lru_cache(maxsize=1)
def engine():
    return local_library.load("prism/scan", "scanner", EXPORTS, ("prism/literal",))


def ordered(work, source, threads, checkpoint=None):
    """Limit queued work as well as running threads. Always join on unwind."""
    if not 1 <= threads <= 256:
        raise ValueError("expected 1..256 workers")
    if threads == 1:
        for args in source:
            if checkpoint:
                checkpoint()
            yield work(*args)
        return
    tasks = iter(source)
    with ThreadPoolExecutor(max_workers=threads, thread_name_prefix="prism") as pool:
        queued = deque()
        try:
            for args in islice(tasks, threads):
                if checkpoint:
                    checkpoint()
                queued.append(pool.submit(work, *args))
            while queued:
                if checkpoint:
                    checkpoint()
                yield queued.popleft().result()
                following = next(tasks, None)
                if following is not None:
                    queued.append(pool.submit(work, *following))
        finally:
            for future in queued:
                future.cancel()


def locate(raw, needle, *, threads=1, window=WINDOW, checkpoint=None):
    if not 1 <= len(needle) <= 4096 or not 1 <= window <= 1048576:
        raise ValueError("expected a nonempty literal of at most 4096 bytes")
    core = engine()

    def work(lo, hi):
        out = bytearray((hi-lo)*8)
        n = core.call("locate", raw, needle, lo, hi, out)
        if n > hi-lo:
            raise ValueError("rejected match window")
        return memoryview(out)[:n*8]

    def shards():
        for start in range(0, len(raw), window):
            yield start, min(len(raw), start+window)

    for block in ordered(work, shards(), threads, checkpoint):
        for pos, in struct.iter_unpack("<Q", block):
            yield pos


def matches(raw, needle=None, *, threads=1, checkpoint=None):
    newlines = locate(raw, b"\n", checkpoint=checkpoint)
    line = 1
    if needle is None:
        start = 0
        for end in newlines:
            length = end-start-int(end > start and raw[end-1] == 13)
            yield dict(offset=start, length=length, line=line)
            line += 1
            start = end+1
        if start < len(raw):
            yield dict(offset=start, length=len(raw)-start, line=line)
        return
    end = next(newlines, len(raw))
    for pos in locate(raw, needle, threads=threads, checkpoint=checkpoint):
        while end < pos:
            line += 1
            end = next(newlines, len(raw))
        yield dict(offset=pos, length=len(needle), line=line)


def metric_pages(raw, *, threads=1, checkpoint=None):
    """A page never splits a record. The longest input record is one MiB."""
    core = engine()

    def chunks():
        start = 0
        while start < len(raw):
            end = min(len(raw), start + 2*WINDOW)
            if end < len(raw):
                stop = raw.rfind(b"\n", start, end)
                if stop < start:
                    stop = raw.find(b"\n", end, min(len(raw), start+1048576))
                if stop < 0:
                    if len(raw)-start > 1048576:
                        raise CliDiag("E_LIMIT", start, "telemetry record exceeds one MiB")
                    end = len(raw)
                else:
                    end = stop+1
            yield start, end
            start = end

    def work(start, end):
        # Eleven bytes plus the delimiter is the shortest valid record.
        possible = min(METRICS.capacity(), (end-start+11)//12)
        buf = bytearray(56+((possible+15)//16)*768)
        struct.pack_into("<7Q", buf, 0, 6, *METRICS.ids)
        with memoryview(raw)[start:end] as view:
            count = core.call("telemetry", view, buf)
        if count >> 32:
            offset = start + (count & 0xffffffff)
            message = {1: "expected six unsigned CSV fields", 2: "unsigned CSV field overflow",
                       3: "invalid telemetry dimensions"}[count >> 32]
            raise CliDiag("E_WIRE_CORRUPT", offset, message)
        size = 56+((count+15)//16)*768
        return Batch(METRICS, bytes(memoryview(buf)[:size]), count, full(count), ((),)*6, METRICS)

    yield from ordered(work, chunks(), threads, checkpoint)


def scan(raw, args, *, checkpoint=None):
    threads = args.get("threads", 1)
    needle = args.get("arg_needle")
    if args.get("metrics"):
        if needle is not None:
            raise CliDiag("E_FLAG", 0, "metrics accepts records without a search literal")
        yield from metric_pages(raw, threads=threads, checkpoint=checkpoint)
        return
    rows = matches(raw, needle.encode() if needle is not None else None,
                   threads=threads, checkpoint=checkpoint)
    while True:
        chunk = list(islice(rows, MATCH.capacity()))
        if not chunk:
            return
        yield Batch.from_rows(MATCH, chunk)

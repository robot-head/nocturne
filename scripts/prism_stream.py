"""Stream typed table leases into GlassTerm, with explicit byte adapters at the edge."""
from dataclasses import dataclass, replace
from itertools import chain, islice
import json
import struct

import conduit
from prism_columns import Batch, full, identifier
from prism_schema import CliDiag
from prism_wire import (canonical_json, envelope, hexadecimal, inspect, legacy, read_word,
                        FRAME, WORD)
from vesh_plan import BYTES, DIAGNOSTICS

LIMIT = 64 << 20


def encode(obj):
    return (json.dumps(obj, ensure_ascii=True, separators=(",", ":"), allow_nan=False)+"\n").encode()


def bounded(chunks, limit=LIMIT):
    result = bytearray()
    for chunk in chunks:
        if len(chunk) > limit-len(result):
            raise CliDiag("E_LIMIT", len(result), "byte conversion exceeds the session budget")
        result.extend(chunk)
    return bytes(result)


def line(row):
    return ("\t".join(json.dumps(v, ensure_ascii=True) if isinstance(v, str) else str(v)
                     for v in row.values())+"\n").encode()


def plain(batch):
    if batch.storage == batch.layout and batch.masks == full(batch.count):
        return batch
    return Batch.from_rows(batch.layout, batch.rows())


@dataclass(frozen=True, repr=False)
class Stream:
    layout: object
    data: object

    @classmethod
    def raw(cls, payload=b""):
        return cls(BYTES, payload)

    @classmethod
    def table(cls, layout, rows):
        return cls(layout, (Batch.from_rows(layout, rows),) if rows else ())

    def rows(self):
        for batch in self.data:
            if batch.layout != self.layout:
                raise CliDiag("E_SCHEMA", 0, "stage output differs from the planned fields")
            yield from batch.rows()

    def freeze(self, checkpoint, limit=LIMIT):
        """Force a finite fork/job result while its input lease is still held."""
        if self.layout == BYTES:
            checkpoint()
            if len(self.data) > limit:
                raise CliDiag("E_LIMIT", 0, "result exceeds the session budget")
            return Stream.raw(bytes(self.data))
        taken, size = [], 0
        for batch in self.data:
            checkpoint()
            size += len(batch.data)+len(batch.masks)+sum(
                len(x.encode(errors="surrogateescape")) for labels in batch.labels for x in labels)
            if size > limit:
                raise CliDiag("E_LIMIT", size, "table exceeds the session budget")
            if isinstance(batch.data, memoryview):
                batch = replace(batch, data=bytes(batch.data))
            taken.append(batch)
        return Stream(self.layout, tuple(taken))

    def drain(self, checkpoint):
        if self.layout != BYTES:
            for _ in self.data:
                checkpoint()

    def as_bytes(self, limit=LIMIT):
        if self.layout == BYTES:
            return self.data
        return bounded((encode(r) for r in self.rows()), limit)

    def checked_legacy(self):
        raw = self.as_bytes()
        for _ in legacy(raw):
            pass
        return Stream.raw(raw)

    def wire(self, args):
        form = args["format"]
        if form == "raw":
            return self
        if form == "utf8":
            return self.checked_legacy()
        if form in ("hex", "unhex"):
            return Stream.raw(hexadecimal(self.data, decode=form == "unhex"))
        if form == "word":
            return Stream.table(WORD, [read_word(self.data, args)])
        if form == "inspect":
            return Stream.table(FRAME, [inspect(self.data)])
        if form == "json":
            if self.layout == BYTES:
                return Stream.raw(canonical_json(bytes(self.data)))
            def array():
                yield b"["
                for i, row in enumerate(self.rows()):
                    if i:
                        yield b","
                    yield encode(row)[:-1]
                yield b"]\n"
            return Stream.raw(bounded(array()))
        if form != "frame":
            raise CliDiag("E_FLAG", 0, "unknown wire format")
        if self.layout == BYTES:
            return Stream.raw(envelope(conduit.TEXT, self.data))
        cap = self.layout.capacity()
        rows = list(islice(self.rows(), cap+1))
        if len(rows) > cap or self.layout.text:
            raise CliDiag("E_LIMIT", cap, "expected a single numeric frame")
        batch = Batch.from_rows(self.layout, rows)
        return Stream.raw(envelope(conduit.TABLE, batch.data, schema=self.layout.schema, rows=len(batch)))


def concat(layout, streams):
    if layout == BYTES:
        return Stream.raw(bounded(s.data for s in streams))
    return Stream(layout, chain.from_iterable(s.data for s in streams))


def diagnostic(exc):
    return Stream.table(DIAGNOSTICS, [exc.row()] if exc else [])


class Terminal:
    """Only the validated display lane may reach a TTY. A file can receive binary."""
    def __init__(self, lane, output, errors, *, machine=False):
        self.lane, self.output, self.errors = lane, output, errors
        self.machine = machine
        self.tty = output.isatty()
        self.capture = self.sample = self.checkpoint = None

    def text(self, data, target=None):
        for page in legacy(data):
            if self.checkpoint is not None:
                self.checkpoint()
            conduit.write_text(self.lane, page, target or self.output)

    def error(self, exc, *, width=1):
        # The low-level diagnostic lane has a closed fixed-width payload.
        code = identifier(exc.code.encode()) & 0xffffffff or 1
        wire = struct.pack("<IIQQQ", code, width, exc.at, exc.undo, 0)
        self.lane.post(conduit.DIAG, wire, 1)
        with self.lane.receive() as frame:
            record, = frame.diagnostics()
        if (record["code"], record["start"], record["end"], record["undo"]) != (
                code, exc.at, exc.at+width, exc.undo):
            raise ValueError("mismatched diagnostic frame")
        if self.machine:
            message = encode(exc.row())
        else:
            recovery = f" (vesh undo {exc.undo})" if exc.undo else ""
            message = (str(exc)+recovery+"\n").encode()
        self.text(message, self.errors)
        return record

    def __call__(self, stream):
        if stream.layout == BYTES:
            if self.tty:
                self.text(stream.data)
            else:
                self.output.write(stream.data)
                self.output.flush()
            return
        if self.tty and not self.machine:
            self.text(("\t".join(stream.layout.names)+"\n").encode())
        for original in stream.data:
            if original.layout != stream.layout:
                raise CliDiag("E_SCHEMA", 0, "unexpected terminal schema")
            batch = plain(original)
            if not len(batch):
                continue
            self.lane.post(conduit.TABLE, bytes(batch.data), batch.count, schema=stream.layout.schema)
            with self.lane.receive() as frame:
                # The label dictionary is local to the current page and cannot
                # be used by a future frame with the same schema.
                conduit.Table(frame, stream.layout.ids)
                lease = replace(batch, data=frame.data)
                self._render(frame, lease)
                if self.capture is not None:
                    self.sample = self.capture(lease)

    def _render(self, frame, lease):
        render = line if self.tty and not self.machine else encode
        for i, row in enumerate(lease.rows()):
            if self.checkpoint is not None and i % 128 == 0:
                self.checkpoint()
            self.output.write(render(row))
        self.output.flush()

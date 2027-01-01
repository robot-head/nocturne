"""Canonical numeric worker input to a closed Astral machine derivation."""
import struct

from machine_image import verifier
from prism_columns import Layout
from prism_scan import MATCH, METRICS
from rv64 import require
from vesh_build import predicates
from vesh_plan import BYTES, Pipeline, Stage
from vesh_syntax import Kind

HEADER = struct.Struct("<8sBBBBHH")
FILTER = struct.Struct("<BBQ")
MAGIC = b"NVSRV001"
COMPARISON = ("", "eq", "gt", "ge", "lt")
MAX_SIZE = HEADER.size+4096+2048*FILTER.size


def encode(pipe):
    """Accept the closed reduction returned by guest_service.reduction."""
    scan = pipe.stages[0]
    pattern = scan.args.get("arg_needle", "").encode("utf-8")
    mode = 2 if scan.args.get("metrics") else int(bool(pattern))
    summary = pipe.stages[-1].args
    flags = int("count" in summary) | (int("sum" in summary) << 1)
    names = scan.output.names
    total = names.index(summary["sum"]) if "sum" in summary else 255
    tests = tuple(predicates(pipe))
    require(flags and len(tests) <= 2048, "invalid service reduction")
    head = HEADER.pack(MAGIC, mode, flags, len(names), total, len(pattern), len(tests))
    body = b"".join(FILTER.pack(i, COMPARISON.index(op), v) for i, op, v in tests)
    return head+pattern+body


def decode(note):
    """Check all extents first. No source text is recovered or evaluated."""
    require(type(note) is bytes and HEADER.size <= len(note) <= MAX_SIZE, "invalid service extent")
    accepted = verifier().call("service", note)
    require(accepted != 0, "machine rejected service encoding")
    _, mode, flags, _, total, size, _ = HEADER.unpack_from(note)
    layout = METRICS if mode == 2 else MATCH
    offset = HEADER.size+size
    scan = {}
    if mode == 1:
        text = note[HEADER.size:offset].decode("utf-8")
        require(all((ord(ch) >= 32 and ch != "\x7f") or ch in "\t\n" for ch in text),
                "invalid service literal")
        scan["arg_needle"] = text
    elif mode == 2:
        scan["metrics"] = True
    stages = [Stage("vscan", scan, 0, BYTES, layout)]
    for column, code, value in FILTER.iter_unpack(note[offset:]):
        args = {"field": layout.names[column], COMPARISON[code]: value}
        stages.append(Stage("vrel", args, 0, layout, layout, Kind.TILE))
    args = {}
    if flags & 1:
        args["count"] = True
    if flags & 2:
        args["sum"] = layout.names[total]
    output = Layout(tuple(args))
    stages.append(Stage("vrel", args, 0, layout, output, Kind.TILE))
    pipe = Pipeline(tuple(stages), output, 0, 0)
    require(accepted == flags and encode(pipe) == note, "noncanonical service representation")
    return pipe

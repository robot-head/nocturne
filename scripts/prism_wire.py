"""Wire conversions and legacy text contracts used by Vesh and Prism."""
from functools import lru_cache
import json
import struct

import conduit as c
import local_library
from prism_columns import Layout
from prism_schema import CliDiag

WORD = Layout(("offset", "width", "value"))
FRAME = Layout(("kind", "schema", "rows", "bytes"))
EXPORTS = {"unpack": ("bytes", "u64", "u64", "u64", "word_buffer"),
           "patch": ("buffer", "u64", "u64", "u64", "u64"),
           "frame": ("bytes", "u64"),
           "hexadecimal": ("bytes", "u64", "buffer")}


@lru_cache(maxsize=1)
def engine():
    return local_library.load("prism/wire", "wire", EXPORTS, ("services/conduit",))


def _bad_offset(raw):
    # Only used for diagnostics after the Vesper checker rejects a page.
    offset = 0
    try:
        text = bytes(raw).decode()
    except UnicodeDecodeError as err:
        text = bytes(raw[:err.start]).decode()
    for ch in text:
        v = ord(ch)
        if ((v < 32 and v not in (9, 10)) or 127 <= v < 160 or
                v in (0x61c, 0x200e, 0x200f) or 0x202a <= v <= 0x202e or 0x2066 <= v <= 0x2069):
            return offset
        offset += len(ch.encode())
    return offset


def legacy(raw):
    """Yield individually printable Conduit pages without splitting UTF-8."""
    start = 0
    while start < len(raw):
        end = min(len(raw), start+c.MAX_BYTES)
        if end < len(raw):
            for _ in range(3):
                if raw[end] & 0xc0 != 0x80:
                    break
                end -= 1
        chunk = raw[start:end]
        header = c.Descriptor(c.TEXT, 0, c.SCHEMA[c.TEXT], len(chunk))
        if not c.data_engine().call("inspect", header.encode(), chunk, header.schema):
            raise CliDiag("E_WIRE_CORRUPT", start+_bad_offset(chunk),
                          "expected printable UTF-8 without terminal controls")
        yield bytes(chunk)
        start = end


def read_word(raw, args):
    offset, width = args.get("offset", 0), args.get("width", 4)
    buf = bytearray(8)
    if not engine().call("unpack", raw, offset, width, int(args.get("little", False)), buf):
        raise CliDiag("E_WIRE_CORRUPT", offset, "word does not fit the input")
    return dict(offset=offset, width=width, value=struct.unpack("<Q", buf)[0])


def patch(raw, args):
    data = bytearray(raw)
    offset = args["offset"]
    if not engine().call("patch", data, offset, args["width"], int(args.get("little", False)),
                         args["value"]):
        raise CliDiag("E_WIRE_CORRUPT", offset, "value or word does not fit the destination")
    return bytes(data)


def hexadecimal(raw, decode=False):
    stop = len(raw)
    if decode and stop and raw[-1] == 10:
        stop -= 1
        if stop and raw[stop-1] == 13:
            stop -= 1
    if decode and stop % 2:
        raise CliDiag("E_WIRE_CORRUPT", stop-1, "unpaired hex digit")
    data = bytearray(stop//2 if decode else stop*2)
    size = c.MAX_BYTES
    for start in range(0, stop, size):
        end = min(stop, start+size)
        offset = start//2 if decode else start*2
        dst = bytearray((end-start)//2 if decode else (end-start)*2)
        status = engine().call("hexadecimal", raw[start:end], int(decode), dst)
        if status != 1:
            raise CliDiag("E_WIRE_CORRUPT", start+max(0, status-2), "invalid hexadecimal digit")
        data[offset:offset+len(dst)] = dst
    return bytes(data)


def envelope(kind, raw, *, schema=None, rows=0):
    tag = c.SCHEMA.get(kind) if schema is None else schema
    if not tag or len(raw) > c.MAX_BYTES:
        raise CliDiag("E_WIRE_CORRUPT", 0, "invalid frame dimensions or schema")
    packet = c.Descriptor(kind, rows, tag, len(raw)).encode()+bytes(raw)
    inspect(packet, tag)
    return packet


def inspect(packet, expected=0):
    valid = engine().call("frame", packet, expected)
    if not valid:
        raise CliDiag("E_WIRE_CORRUPT", 0, "invalid Conduit envelope")
    _, kind, schema, rows, length, _ = c.HEADER.unpack_from(packet)
    return dict(kind=kind, schema=schema, rows=rows, bytes=length)


def canonical_json(raw):
    def unique(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        text = raw.decode("utf-8")
        obj = json.loads(text, object_pairs_hook=unique)
        return (json.dumps(obj, allow_nan=False, sort_keys=True, separators=(",", ":"))+"\n").encode()
    except json.JSONDecodeError as e:
        at = len(e.doc[:e.pos].encode())
    except UnicodeDecodeError as e:
        at = e.start
    except (ValueError, RecursionError):
        at = 0
    raise CliDiag("E_WIRE_CORRUPT", at, "invalid JSON record")

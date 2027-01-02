"""Map bounded Linux compiler reports to a pinned, local Folio source range."""
from dataclasses import dataclass
import json
import struct
from urllib.parse import unquote_to_bytes

from blake3 import blake3

from astral_manifest import check
from linux_project import engine
from oxbow import DIR
from prism_schema import CliDiag
from wallet import RO, relative


def location(filename):
    check(type(filename) is str and len(filename) <= 4095)
    raw = filename.encode()
    if raw.startswith(b"file:///"):
        raw = unquote_to_bytes(raw[7:])
    # Only names relative to the guest process cwd or absolute paths
    # under the explicit workspace mount are eligible.
    return relative(raw.removeprefix(b"/workspace/"))


def documents(raw):
    if len(raw) <= 262144:
        try:
            yield json.loads(raw.decode())
            return
        except (ValueError, RecursionError):
            pass
    for line in raw.split(b"\n", 256)[:256]:
        if 0 < len(line) <= 65536:
            try:
                yield json.loads(line.decode())
            except (ValueError, RecursionError):
                continue


def reports(raw):
    # GCC emits one JSON array. rustc and Cargo emit individual objects.
    # Clang supports SARIF, which uses 1-based Unicode or UTF-16 columns.
    for value in documents(raw):
        try:
            if isinstance(value, list):
                for item in value[:64]:
                    if (isinstance(item, dict) and item.get("locations")
                            and item.get("kind") in ("error", "fatal error")):
                        loc = item["locations"][0]
                        start = loc.get("start", loc["caret"])
                        end = loc.get("finish", start)
                        key = location(start["file"])
                        check(location(end["file"]) == key)
                        yield ("GCC", key, (start["line"], start["byte-column"]),
                               (end["line"], end["byte-column"]), "byte")
            elif isinstance(value, dict) and "runs" in value:
                for run in value["runs"][:4]:
                    units = run.get("columnKind", "utf16CodeUnits")
                    check(units in ("utf16CodeUnits", "unicodeCodePoints"))
                    for item in run["results"][:64]:
                        if item.get("level") != "error" or not item.get("locations"):
                            continue
                        loc = item["locations"][0]["physicalLocation"]
                        key = location(loc["artifactLocation"]["uri"])
                        region = loc["region"]
                        line_no = region["startLine"]
                        a = line_no, region["startColumn"]
                        b = region.get("endLine", line_no), region.get("endColumn", a[1])
                        yield "Clang", key, a, b, units
            elif isinstance(value, dict):
                if value.get("reason") == "compiler-message":
                    value = value["message"]
                if value["level"] != "error":
                    continue
                for span in value["spans"][:64]:
                    if span.get("is_primary") is True:
                        yield ("Rust", location(span["file_name"]), span["byte_start"],
                               span["byte_end"], "absolute")
        except (LookupError, TypeError, ValueError, AttributeError, RecursionError):
            continue


def position(raw, coordinate, units):
    if units == "absolute":
        check(type(coordinate) is int and 0 <= coordinate <= len(raw))
        return coordinate
    line, column = coordinate
    check(type(line) is int and type(column) is int and line > 0 and column > 0)
    lines = raw.split(b"\n")
    check(line <= len(lines))
    base = sum(len(piece)+1 for piece in lines[:line-1])
    text = lines[line-1]
    if units == "byte":
        check(column <= len(text)+1)
        return base+column-1
    scalar = text.decode()
    if units == "utf16CodeUnits":
        encoded = scalar.encode("utf-16-le")
        check(2*(column-1) <= len(encoded))
        return base+len(encoded[:2*(column-1)].decode("utf-16-le").encode())
    check(column <= len(scalar)+1)
    return base+len(scalar[:column-1].encode())


def address(wallet, key):
    with wallet._at(key, RO) as (volume, path):
        return blake3(struct.pack("<Q", volume.volume)+path).digest()


def version(item):
    return blake3(struct.pack("<QQ", item.inode, item.mode)+item.data).digest()


def names(wallet, prefix=b""):
    for entry in wallet.glob():
        if entry.mode & DIR:
            try:
                yield from names(wallet.subdir(entry.name), prefix+entry.name+b"/")
            except PermissionError:
                continue
        else:
            yield prefix+entry.name


@dataclass(frozen=True, repr=False)
class Source:
    path_digest: bytes
    file_digest: bytes
    start: int
    end: int

    def resolve(self, wallet):
        for key in names(wallet):
            if self.path_digest == address(wallet, key):
                item = wallet.read_version(key)
                check(version(item) == self.file_digest, "The compiler input has changed")
                a, b = (len(item.data[:offset].decode()) for offset in (self.start, self.end))
                return key, item, a, b
        raise ValueError("The compiler input is no longer available")


class CompilerError(CliDiag):
    """Only a validated coordinate and local fingerprints survive conversion."""

    def __init__(self, compiler, source, status):
        # This was a discarded private layer. Its epoch is never offered as
        # an undo of an unrelated committed volume generation.
        super().__init__(f"E_LINUX_{status}", source.start, compiler+" reported an error")
        self.source = source


def diagnostic(project, result):
    if not result.status or project is None:
        return None
    for tool, path, begin, finish, units in reports(result.stderr):
        if path not in project.initial:
            continue
        data = project.initial[path][1]
        if not data:
            continue
        try:
            start = position(data, begin, units)
            end = position(data, finish, units)
            check(start <= end <= len(data) and start < len(data))
            data[:start].decode()
            if (end == start or units == "byte") and end < len(data):
                end += len(data[end:].decode()[0].encode())
            data[:end].decode()
            data[end:].decode()
        except ValueError:
            continue
        fields = bytearray(24)
        check(engine().call("diagnostic", result.status, start, project.epoch, fields))
        check(struct.unpack("<3Q", fields) == (result.status, start, project.epoch))
        directory = project.directory
        pin = Source(address(directory, path), version(directory.read_version(path)), start, end)
        return CompilerError(tool, pin, result.status)
    return None

"""Read typed Prism declarations, produce bounded decoders and Lean witnesses."""
from dataclasses import dataclass
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import struct

import local_library
from rv64 import ROOT
from wallet import Right

KINDS = {"bool": 1, "u64": 2, "Text": 3, "Relative": 4, "SecretToken": 5, "Field": 6, "Pattern": 7}
SLOT = struct.Struct("<QQ")
ENTRY = struct.Struct("<IBBH")
SCHEMA = struct.Struct("<QQQQ")
MAX_WORD = (1 << 64) - 1
ERRORS = {
    1: ("E_WIRE_CORRUPT", "malformed argument packet"),
    2: ("E_FLAG", "unknown flag or extra positional argument"),
    3: ("E_FLAG", "duplicate flag"),
    4: ("E_FLAG", "missing required argument"),
    5: ("E0200", "wrong flag value type"),
    6: ("E1599", "unsigned integer outside the declared bounds"),
    7: ("E_PATH", "invalid relative name"),
}


class CliDiag(ValueError):
    """Never retain user text, expanded arguments or capability identifiers."""

    def __init__(self, code, at, message, *, undo=0):
        self.code, self.at, self.message, self.undo = code, at, message, undo
        self.command = False
        super().__init__(f"{code} at byte {at}: {message}")

    def row(self):
        return dict(code=self.code, offset=self.at, message=self.message,
                    capability="Redacted", recovery=f"vesh undo {self.undo}" if self.undo else "")


@dataclass(frozen=True, repr=False)
class Value:
    data: str
    secret: bool = False
    glob: bool = False


@dataclass(frozen=True)
class Param:
    name: str
    type: str
    required: bool
    position: int
    bounds: tuple | None

    @property
    def flag(self):
        return self.name.replace("_", "-")

    @property
    def key(self):
        return self.position or int.from_bytes(self.flag.encode("ascii"), "little")

    def schema(self):
        kind = 2 if self.bounds else KINDS[self.type]
        lo, hi = self.bounds[1:] if self.bounds else (0, MAX_WORD)
        return SCHEMA.pack(self.key, kind | (256 if self.required else 0), lo, hi)

    def usage(self):
        prefix = self.name[4:] if self.position else "--"+self.flag
        if self.type != "bool":
            prefix += ("=" if not self.position else ":")+self.type
            if self.bounds and self.type != "u64":
                prefix += f"({self.bounds[1]}..{self.bounds[2]})"
        return prefix if self.required else "["+prefix+"]"


@dataclass(frozen=True)
class Tool:
    name: str
    in_row: str
    out_row: str
    rights: Right
    effects: tuple
    help: str
    args: str
    params: tuple

    @property
    def schema(self):
        return b"".join(p.schema() for p in self.params)

    @property
    def flags(self):
        return {"--"+p.flag: p for p in self.params if not p.position}

    def usage(self):
        usage = " ".join(p.usage() for p in self.params)
        return (f"prism {self.name} {usage}\n{self.help}\n"
                f"{self.in_row} -> {self.out_row}   [{', '.join(self.effects)}]\n")

    def parse(self, arguments, at=0):
        packet = bytearray()
        values = {}
        for key, val, offset in arguments:
            if key is not None and not re.fullmatch(r"--[a-zA-Z_][a-zA-Z_0-9-]{0,7}", key):
                raise CliDiag("E_FLAG", offset, ERRORS[2][1])
            name = key[2:].encode("ascii") if key else b""
            if val is None:
                tag, data = 0, b""
            else:
                tag = 2 if val.secret else 3 if val.glob else 1
                data = val.data.encode()
            if len(data) > 65535 or len(packet)+8+len(name)+len(data) > 131072:
                raise CliDiag("E_LIMIT", offset, "argument packet too large")
            packet += ENTRY.pack(offset, len(name), tag, len(data)) + name
            values[len(packet)] = val
            packet += data
        slots = bytearray(SLOT.size*len(self.params))
        error = parser().call("parse_flags", self.schema, bytes(packet), slots)
        if error:
            code, message = ERRORS[error >> 32]
            raise CliDiag(code, at if error >> 32 == 4 else error & 0xffffffff, message)
        result = {}
        for param, (present, value) in zip(self.params, SLOT.iter_unpack(slots), strict=True):
            if not present:
                continue
            if param.type == "bool":
                value = True
            elif param.bounds is None:
                val = values[value >> 32]
                if (len(val.data.encode()) != value & 0xffffffff or
                        (present == 3) != val.secret or (present == 4) != val.glob):
                    raise CliDiag("E_WIRE_CORRUPT", at, "argument span mismatch")
                value = val if val.secret or val.glob else val.data
                if param.type == "Field":
                    value = value.removeprefix("@")
            result[param.name] = value
        return result


@lru_cache(maxsize=1)
def parser():
    return local_library.load("prism/bridge", "prism", {"parse_flags": ("bytes", "bytes", "buffer")},
                              ("prism", "services/wallet"))


def catalogue(source):
    limits = {"u64": ("u64", 0, MAX_WORD)}
    for name, base, lo, hi in re.findall(
            r"pub type (\w+)Value = \{\s*n: (u16|u64) \| n >= (\d+) && n <= (\d+)\s*\};"
            r"\s*pub copy struct \1 \{\s*pub value: \1Value,\s*\}", source):
        if name in limits or name in KINDS or not 0 <= int(lo) <= int(hi) < 1 << int(base[1:]):
            raise ValueError("invalid refinement declaration")
        limits[name] = (base, int(lo), int(hi))
    result = {}
    for block in source.split("// prism ")[1:]:
        header, doc, body = block.strip().split("\n", 2)
        name, input_row, output_row, rights, ceiling = header.split()
        if (name in result or not re.fullmatch(r"[a-z][a-z0-9-]*", name) or
                not doc.startswith("// ") or not re.fullmatch(r"[A-Za-z,]+", ceiling)):
            raise ValueError("invalid Prism declaration")
        fields = []
        declaration, *lines, close = body.splitlines()
        args = re.fullmatch(r"pub copy struct (\w+Args) \{", declaration)
        if not args or close != "}":
            raise ValueError(f"bad declaration for {name}")
        position = 0
        optional = False
        for line in lines:
            match = re.fullmatch(r"    pub (\w+): (?:Option\[(\w+)\]|(\w+)),", line)
            if not match:
                raise ValueError(f"unrecognized field in {name}")
            field, option, mandatory = match.groups()
            kind = option or mandatory
            if kind not in limits and kind not in KINDS:
                raise ValueError(f"unknown type {kind}")
            if field.startswith("arg_"):
                if optional and mandatory or kind == "bool":
                    raise ValueError("invalid positional argument")
                position += 1
                optional = bool(option)
            elif position or len(field) > 8 or kind == "bool" and option:
                raise ValueError("invalid flag layout")
            fields.append(Param(field, kind, bool(mandatory) and kind != "bool", position,
                                limits.get(kind)))
        if not 1 <= len(fields) <= 32 or len({p.key for p in fields}) != len(fields):
            raise ValueError("invalid argument keys")
        mask = Right(0)
        for right in rights.split(","):
            if right != "-":
                mask |= Right[right]
        result[name] = Tool(name, input_row, output_row, mask, tuple(ceiling.split(",")), doc[3:],
                            args[1], tuple(fields))
    return result


TOOLS = catalogue((ROOT / "prism/src/args.ves").read_text())


def witness(tool):
    keys = ", ".join(str(p.key) for p in tool.params)
    bounds = ", ".join(f"({p.bounds[1]}, {p.bounds[2]})" for p in tool.params if p.bounds)
    name = tool.args
    return f"""namespace {name}
def keys : List Nat := [{keys}]
def ranges : List (Nat × Nat) := [{bounds}]
def rights : Nat := {int(tool.rights)}
theorem unambiguous : keys.Nodup := by decide
theorem bounded : keys.length ≤ 32 ∧ rights < 8192 := by decide
theorem inhabited : ranges.all (fun r => decide (r.1 ≤ r.2)) := by decide
end {name}
"""


def constructor(name, bounds):
    # Wave 204 can prove the scalar field invariant in a standalone
    # function. The impl handles decoding, optionality and diagnostics.
    base, lo, hi = bounds
    guard = (f"n >= {lo} && " if lo else "") + f"n <= {hi}"
    return f"""fn checked_{name.lower()}(n: {base}) -> Option[{name}] eff [] {{
    if {guard} {{
        Option::Some({name} {{ value: n }})
    }} else {{
        Option::None
    }}
}}
"""


def typed_field(param, index):
    at = index * SLOT.size
    present = f"view.try_read_u64_le({at}).unwrap_or(0)"
    payload = f"view.try_read_u64_le({at+8}).unwrap_or(0)"
    if param.type == "bool":
        return f"let v{index} = {present} != 0;"
    prefix = f"let v{index}: {param.type} = "
    value = payload
    checks = ""
    if param.bounds and param.type != "u64":
        base, lo, hi = param.bounds
        checks = f"""let bits = {payload};
            if bits < {lo} || bits > {hi} {{ return Result::Err(invalid()); }}
            let n = bits as% {base};""" if base != "u64" else f"let n = {payload};"
        checks += f"""
            let checked = match checked_{param.type.lower()}(n) {{
                Option::Some(x) => x,
                Option::None => return Result::Err(invalid()),
            }};"""
        value = "checked"
    elif not param.bounds:
        glob = f", glob: {present} == 4" if param.type == "Pattern" else ""
        value = f"{param.type} {{ span: {payload}{glob} }}"
    if param.required:
        return f"{prefix}{{ {checks} {value} }};"
    return f"""let v{index}: Option[{param.type}] = if {present} == 0 {{
            Option::None
        }} else {{
            {checks}
            Option::Some({value})
        }};"""


def target(tool):
    size = len(tool.schema)
    tool_type = tool.args.removesuffix("Args")+"Tool"
    imports = sorted({tool.args} | {p.type for p in tool.params if p.type not in ("bool", "u64")})
    rows = sorted({tool.in_row, tool.out_row})
    refined = {p.type: p.bounds for p in tool.params if p.bounds and p.type != "u64"}
    constructors = "\n".join(constructor(name, bounds) for name, bounds in refined.items())
    declarations = "\n        ".join(typed_field(p, i) for i, p in enumerate(tool.params))
    fields = ", ".join(f"{p.name}: v{i}" for i, p in enumerate(tool.params))
    return f"""// Derived from prism/src/args.ves
use @nocturne/prism::{{CliTool, CliDiag, decode}};
use @nocturne/prism::args::{{{', '.join(imports)}}};
use @nocturne/prism::rows::{{{', '.join(rows)}}};
pub copy struct {tool_type} {{ version: u64, }}

fn invalid() -> CliDiag eff [] {{
    CliDiag {{ err_code: 1, byte_offset: 0, undo_tx_epoch: 0 }}
}}

{constructors}
impl CliTool for {tool_type} {{
    type Args = {tool.args};
    type InRow = {tool.in_row};
    type OutRow = {tool.out_row};
    type Diag = CliDiag;
    fn parse(in self, in packet: Slice[u8]) -> Result[{tool.args}, CliDiag] eff [] {{
        if self.version != 1 {{ return Result::Err(invalid()); }}
        let schema: [u8; {size}] = [{', '.join(map(str, tool.schema))}];
        let mut slots = [0u8; {size//2}];
        let d = decode(in schema[0..{size}], in packet, inout slots[0..{size//2}]);
        if d.err_code != 0 {{ return Result::Err(d); }}
        let view = slots[0..{size//2}];
        {declarations}
        Result::Ok({tool.args} {{ {fields} }})
    }}
}}

pub fn validate(in packet: Slice[u8]) -> u64 eff [] {{
    let tool = {tool_type} {{ version: 1 }};
    match tool.parse(in packet) {{
        Result::Ok(_) => 0,
        Result::Err(d) => (widen_u64(d.err_code) <<% 32) | d.byte_offset,
    }}
}}
"""


def generate(directory):
    dest = Path(directory)
    dest.mkdir(parents=True, exist_ok=True)
    for tool in TOOLS.values():
        base = dest / tool.name
        (base / "src").mkdir(parents=True, exist_ok=True)
        (base / "Loom.toml").write_text(f"""[package]
name = "@nocturne/prism-{tool.name}"
version = "0.1.0"
edition = "2026"
capability_ceiling = {json.dumps(tool.effects)}
[dependencies]
"@nocturne/prism" = {{ version = "^0.1", path = {json.dumps(os.path.relpath(ROOT / "prism", base))} }}
""")
        (base / "src/lib.ves").write_text(target(tool))
        (base / "help.txt").write_text(tool.usage())
    (dest / "Prism.lean").write_text("namespace Prism\n"+"\n".join(map(witness, TOOLS.values()))+
                                     "\nend Prism\n")
    (dest / "completions.json").write_text(json.dumps(
        {name: list(tool.flags) for name, tool in TOOLS.items()}, indent=2)+"\n")


if __name__ == "__main__":
    import sys
    generate(sys.argv[1] if len(sys.argv) > 1 else ROOT / "build/prism")

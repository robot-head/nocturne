"""Extract the two verified XDP sections for the Vesper interpreter replay."""
from pathlib import Path
import struct
import sys

from rv64 import require


def instructions(path, ring):
    data = path.read_bytes()
    require(data.startswith(b"\x7fELF\x02\x01\x01") and
            struct.unpack_from("<HH", data, 16) == (1, 247), "expected ELF64 LE BPF")
    offset, = struct.unpack_from("<Q", data, 40)
    size, count, strings = struct.unpack_from("<HHH", data, 58)
    require(size == 64 and strings < count and offset + size * count <= len(data),
            "bad BPF section headers")

    def section(i):
        index, kind, flags, _, start, length = struct.unpack_from("<IIQQQQ", data, offset + i * size)
        require(start + length <= len(data), "bad BPF section range")
        return index, kind, flags, data[start:start+length]

    names = section(strings)[3]
    sections = {}
    for i in range(1, count):
        index, kind, flags, raw = section(i)
        name = names[index:names.index(0, index)].decode("ascii")
        require(name not in sections, "duplicate BPF section")
        sections[name] = (kind, flags, raw)
    kind, flags, program = sections["xdp"]
    require(kind == 1 and flags & 4 and 0 < len(program) <= 32768 and len(program) % 8 == 0,
            "bad XDP text")
    require(all(sections[name][2] for name in ("license", ".BTF", ".BTF.ext")), "missing BPF metadata")
    relocs = [key for key in sections if key.startswith(".rel")]
    if ring:
        require(len(sections[".maps"][2]) == 16 and relocs == [".relxdp"],
                "expected exactly one ring map")
        slot, info = struct.unpack("<QQ", sections[".relxdp"][2])
        require(slot % 8 == 0 and info & 0xffffffff == 1 and
                program[slot:slot+16] == b"\x18\x11" + bytes(14),
                "the interpreter expects a relocation for map zero")
        symbols = sections[".symtab"][2]
        name, = struct.unpack_from("<I", symbols, (info >> 32) * 24)
        require(sections[".strtab"][2][name:].startswith(b"alerts\0"), "unexpected ring name")
    else:
        require(not relocs and ".maps" not in sections, "unexpected checksum map")
    return program


def harness(ingress, checksum):
    # Literal u8 data goes only into a private test build. No object or
    # generated instruction array is persisted in the source tree.
    result = ["\npub fn main() -> u64 {"]
    lengths = []
    for name, path, ring in (("lane", ingress, True), ("check", checksum, False)):
        raw = instructions(path, ring)
        lengths.append(len(raw))
        result.append(f"    let {name}: [u8; {len(raw)}] = [")
        for i in range(0, len(raw), 16):
            result.append("        " + ", ".join(map(str, raw[i:i+16])) + ",")
        result.append("    ];")
    result.append(f"    verify(in lane[0..{lengths[0]}], in check[0..{lengths[1]}])")
    return "\n".join([*result, "}", ""])


if __name__ == "__main__":
    sys.stdout.write(harness(*map(Path, sys.argv[1:])))

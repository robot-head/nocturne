"""Inspect a fresh compiler artifact. No execution or loading of the inspected program."""
from dataclasses import dataclass
from io import BytesIO
import os
from pathlib import Path
import re
import shutil
from struct import unpack_from
import subprocess
import tempfile

from blake3 import blake3
from elftools.elf.elffile import ELFFile

from rv64 import VESPER, require


@dataclass(frozen=True, slots=True)
class Line:
    address: int
    encoding: str
    instruction: str
    source_line: int | None = None


@dataclass(frozen=True, slots=True)
class Output:
    target: str
    source: str
    artifact: str
    evidence: str
    lines: tuple[Line, ...]


def run(folder, *args):
    compiler = shutil.which(VESPER)
    if not compiler:
        raise FileNotFoundError("Vesper compiler unavailable")
    r = subprocess.run([Path(compiler).resolve(), *args], cwd=folder,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=180,
                       env=dict(os.environ, VESPER_VERIFIED_PROTOCOL="words", NO_COLOR="1"))
    require(r.returncode == 0 and len(r.stdout) <= 4 << 20, "compiler declined this lens")
    return r.stdout


def snapshot(data):
    # Standalone expressions and declarations. Do not resolve files, macros
    # or packages from the workspace as part of a source inspection.
    require(type(data) is bytes and 0 < len(data) <= 1 << 18 and b"\0" not in data,
            "invalid lens revision")
    data.decode("utf-8")
    require(not re.search(rb"\b(?:include(?:_str|_bytes)?|use|mod|import|macro|forge|extern)\b", data),
            "only standalone sources are supported")
    return blake3(data).hexdigest()


def rv64(image, report):
    import capstone
    from wasm_native import inspect

    length = inspect("rv64", image)
    require(b"verified codegen, Riscv64 Linux, "+str(length).encode()+b" bytes of code)" in report,
            "missing verified RV64 build")
    body = image[-length:]
    base = 0x400000+len(image)-length
    require(len(body) % 4 == 0 and 0 < length <= 262144, "bad RV64 code length")
    decoder = capstone.Cs(capstone.CS_ARCH_RISCV, capstone.CS_MODE_RISCV64)
    rows = []
    for addr, size, op, operands in decoder.disasm_lite(body, base):
        require(size == 4 and addr == base+4*len(rows), "discontinuous RV64 text")
        offset = addr-base
        rows.append(Line(addr, body[offset:offset+4].hex(), (op+" "+operands).rstrip()))
    require(4*len(rows) == length, "incomplete RV64 decode")
    return "verified RV64 codegen", tuple(rows)


def line_map(types, ext, code, source):
    # BTF v1 line_info records identify a section and a byte offset. Bind the
    # file name and trimmed source text to this exact snapshot before use.
    magic, ver, flags, head, _, _, start, size = unpack_from("<HBB5I", types)
    require((magic, ver, flags, head) == (0xeb9f, 1, 0, 24) and head+start+size <= len(types),
            "bad BTF type header")
    names = types[head+start:head+start+size]

    def string(i):
        require(i < len(names), "BTF string out of bounds")
        return names[i:names.index(0, i)]

    magic, ver, flags, head, _, _, offset, length = unpack_from("<HBB5I", ext)
    require((magic, ver, flags, head) == (0xeb9f, 1, 0, 32) and head+offset+length <= len(ext),
            "bad BTF extension header")
    fields = ext[head+offset:head+offset+length]
    stride, section, n = unpack_from("<III", fields)
    require(stride == 16 and n and 12+stride*n == length and string(section) == b"xdp",
            "unsupported BTF line records")
    lines = source.split(b"\n")
    mapping = {}
    last = -1
    for i in range(n):
        pc, file, text, position = unpack_from("<4I", fields, 12+i*stride)
        line = position >> 10
        require(last < pc < len(code) and not pc % 8 and string(file) == b"entry.ves",
                "bad XDP line position")
        require(0 < line <= len(lines) and string(text) == lines[line-1].strip(), "stale XDP source")
        mapping[pc] = line
        last = pc
    return mapping


def xdp(image, report, source):
    elf = ELFFile(BytesIO(image))
    require(elf.elfclass == 64 and elf.little_endian and elf["e_machine"] == "EM_BPF"
            and elf["e_type"] == "ET_REL", "expected ELF64 BPF")
    sections = {s.name: s for s in elf.iter_sections()}
    require(len(sections) == elf.num_sections() and {"xdp", ".BTF", ".BTF.ext"} <= sections.keys(),
            "missing XDP metadata")
    code = sections["xdp"].data()
    require(sections["xdp"]["sh_flags"] & 4 and 0 < len(code) <= 32768 and not len(code) % 8,
            "bad XDP section")
    at = line_map(sections[".BTF"].data(), sections[".BTF.ext"].data(), code, source)
    rendered = report.decode("utf-8")
    match = re.search(r"stack main: worst case (\d+) bytes of 512 byte budget \(ok\)", rendered)
    require(match and int(match[1]) <= 512 and "ebpf check: 'main' accepted" in rendered,
            "missing eBPF checker report")
    rows, pc, line = [], 0, None
    for index, op in re.findall(r"^\s*(\d+): (.+)$", rendered, re.MULTILINE):
        require(pc < len(code) and int(index)*8 == pc, "missing BPF instruction")
        line = at.pop(pc, line)
        size = 16 if code[pc] == 0x18 else 8
        require(pc+size <= len(code) and (size == 16) == op.startswith("LdImm64"), "BPF width")
        rows.append(Line(pc, code[pc:pc+size].hex(), op, line))
        pc += size
    require(pc == len(code) and not at, "incomplete BPF decode")
    return "Vesper eBPF checker, stack "+match[1]+"/512 B", tuple(rows)


def inspect_revision(data, target):
    digest = snapshot(data)
    require(target in ("rv64", "bpf"), "unknown instruction lens")
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp)/"entry.ves", Path(tmp)/"entry.elf"
        src.write_bytes(data)
        if target == "rv64":
            evidence = run(tmp, "build", src.name, "--codegen", "verified",
                           "--target", "riscv64-unknown-linux-gnu", "-o", dst.name)
        else:
            run(tmp, "build", src.name, "--target", "bpf", "--simple", "-o", dst.name)
            evidence = run(tmp, "ebpf", "check", dst.name, "--stack-budget", "512", "--disassemble")
        require(dst.stat().st_size <= 4 << 20 and src.read_bytes() == data, "lens inputs changed")
        image = dst.read_bytes()
        state, rows = rv64(image, evidence) if target == "rv64" else xdp(image, evidence, data)
        return Output(target, digest, blake3(image).hexdigest(), state, rows)

"""Link a freestanding user module and embed only the image Astral admitted."""
import json
from pathlib import Path
import struct
import subprocess

from capsule_layout import ENTRY, MAX_TEXT, PAYLOAD, PEER
from rv64 import ROOT, require, zig

ABI = ROOT / "nucleus/user"
TARGETS = {
    "riscv64": (1, "riscv64gc", "elf64lriscv"),
    "aarch64": (2, "aarch64", "aarch64elf"),
    "x86_64": (3, "x86_64", "elf_x86_64"),
}


def capsule(work, arch, module, loader, sources, *, name, defines=(), extra_objects=()):
    isa, _, machine = TARGETS[arch]
    opts = [] if arch == "riscv64" else ["-mgeneral-regs-only"]
    opts.extend(defines)
    objects = []
    for source in [*sources, ABI/"entry.S"]:
        obj = work / (Path(source).name + ".o")
        subprocess.run([*zig(), "cc", "-target", f"{arch}-linux-gnu", *opts,
                        "-ffreestanding", "-nostdlib", "-fno-stack-protector", "-fno-pic",
                        "-fno-builtin", "-ffunction-sections", "-Oz", "-g0", "-c",
                        source, "-o", obj], check=True)
        objects.append(obj)
    elf = work / (name + ".elf")
    subprocess.run([*zig(), "ld.lld", "-m", machine, "-static", "--gc-sections",
                    "--no-relax", "-z", "max-page-size=4096", "-T", ABI / "user.ld",
                    *objects, *([module] if module else []), *extra_objects, "-o", elf], check=True)
    raw = elf.read_bytes()
    text = loader.call("capsule", isa, raw)
    require(0 < text <= MAX_TEXT, f"{arch} capsule denied by Astral")
    require(loader.call("capsule", isa, raw[:100]) == 0 and
            loader.call("capsule", isa, raw[:68] + b"\x07" + raw[69:]) == 0,
            "truncated or writable code admitted")
    # Copy the exact buffer checked above, never reopen a package by path.
    payload = bytearray(PAYLOAD)
    for i in range(3):
        _, _, offset, va, _, size, _, _ = struct.unpack_from("<IIQQQQQQ", raw, 64 + 56 * i)
        start = va - ENTRY
        payload[start:start + size] = raw[offset:offset + size]
    require(len(payload) == PAYLOAD, "bad load range")
    flat = work / (name + ".bin")
    flat.write_bytes(payload)
    init = work / "payload.S"
    init.write_text('.section .user,"ax"\n.globl init\ninit:\n.incbin ' +
                    json.dumps(str(flat)) + '\n.globl image_end\nimage_end:\n')
    return init, text


def pair(work, client="user", worker="worker"):
    """Embed two Astral-checked capsules at disjoint physical offsets."""
    files = [work / (name + ".bin") for name in (client, worker)]
    require(files[0] != files[1] and all(p.stat().st_size == PAYLOAD for p in files),
            "invalid capsule pair")
    init = work / "paired.S"
    init.write_text('.section .user,"ax"\n.globl init\ninit:\n.incbin ' +
                    json.dumps(str(files[0])) + f'\n.org {PEER}, 0\n.incbin ' +
                    json.dumps(str(files[1])) + '\n.globl image_end\nimage_end:\n')
    return init

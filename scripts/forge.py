"""Regenerate boot tables with the import-free Nocturne Forge component."""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as XML

from forge_host import FUEL
from local_program import build
from rv64 import ROOT, VESPER, require

FORGE = ROOT/"nucleus/forge"
HOST = ROOT/"scripts/forge_host.py"
HEADER = "// Forge output from scripts/forge.py. Edit nucleus/forge/data and regenerate.\n"
OFFSETS = ROOT/"drivers/transport/src/mmio.ves"
DISPATCH = ROOT/"nucleus/src/dispatch.ves"


def registers(raw):
    require(0 < len(raw) <= 16384 and b"<!" not in raw, "unsupported SVD")
    dev = XML.fromstring(raw)
    peripherals = dev.findall("peripherals/peripheral")
    require(dev.tag == "device" and dev.findtext("addressUnitBits") == "8"
            and dev.findtext("size") == "32" and len(peripherals) == 1,
            "expected a single 32-bit device")
    device, = peripherals
    require(device.findtext("name") == "VirtioBlock"
            and device.findtext("baseAddress") == "0x10001000", "unexpected MMIO region")
    names, offsets = {}, set()
    for reg in device.findall("registers/register"):
        require([c.tag for c in reg] == ["name", "addressOffset", "access"],
                "unexpected register shape")
        name, number, access = (c.text or "" for c in reg)
        require(re.fullmatch("[A-Z][A-Z0-9_]{0,31}", name) and name not in names,
                "invalid or repeated register")
        require(re.fullmatch(r"0|[1-9][0-9]{0,3}", number), "invalid MMIO offset")
        offset = int(number)
        require(offset % 4 == 0 and offset < 4096 and offset not in offsets,
                "out-of-range or repeated register offset")
        require(access in ("read-only", "write-only", "read-write"), "invalid MMIO mode")
        names[name] = (offset, access)
        offsets.add(offset)
    require(len(names) == 24, "incomplete VirtIO register set")
    return names


def syscalls(text, source):
    names = {}
    for row in text.splitlines(keepends=True):
        match = re.fullmatch(r"([A-Z][a-zA-Z]*) ([1-9][0-9]{0,4})\n", row)
        require(match, "invalid syscall declaration")
        name, tag = match[1], int(match[2])
        require(name not in names and tag not in names.values() and tag <= 65535, "invalid syscall")
        names[name] = tag
    enum = source.partition("pub copy enum SyscallOp: repr u16 {")[2].partition("}")[0]
    require(0 < len(names) <= 32 and enum.strip().splitlines() ==
            [f"{name} = {tag}," if i == 0 else f"    {name} = {tag},"
             for i, (name, tag) in enumerate(names.items())], "syscall enum differs from table")
    return names


def expand(component, source, namespace, *, fuel=FUEL):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"request.ves"
        path.write_text(source)
        return subprocess.check_output([
            VESPER, "forge", "wasm", "expand", path, "--host", HOST, "--component", component,
            "--package", namespace, "--out", tmp, "--fuel", str(fuel)],
            text=True, timeout=90)


def offsets(component, table):
    template = (FORGE/"offset.ves.in").read_text()
    lines = [HEADER]
    for name, (number, mode) in table.items():
        result = expand(component, template.replace("REGISTER", name), "@nocturne/rv64")
        expected = f"fn value() -> u64 {{ {number} }}"
        require(result.strip() == expected, f"Forge offset mismatch for {name}")
        lines.append(f"// {mode}\npub const {name}: u64 = {number};\n")
    return "".join(lines)


def dispatch(component, table):
    # Forge keeps the helper at definition scope and renames the invocation's
    # argument. Check the complete expanded term before exposing the decoder.
    template = (FORGE/"dispatch.ves.in").read_text()
    result = expand(component, template, "@nocturne/nucleus").strip()
    helper, function = result.split("fn dispatch(")
    require(helper.strip() == template.partition("#[wasm_macro")[0].strip(), "changed selector")
    name = function.partition(":")[0]
    require(re.fullmatch(r"__forge_local_[0-9]+", name), "absent hygienic binder")
    term = "0"
    for tag in reversed(table.values()):
        term = f"pick({name}, {tag}, {term})"
    require(function == f"{name}: u64) -> u64 {{ {term} }}", "invalid Forge dispatcher")
    return HEADER + helper + "pub fn dispatch(" + function + "\n"


def generate(component):
    regs = registers((FORGE/"data/virtio.svd").read_bytes())
    calls = syscalls((FORGE/"data/syscalls.tbl").read_text(), (ROOT/"nucleus/src/lib.ves").read_text())
    emitted = {DISPATCH: dispatch(component, calls), OFFSETS: offsets(component, regs)}
    with TemporaryDirectory() as tmp:
        for path, text in emitted.items():
            src = Path(tmp)/path.name
            src.write_text(text)
            subprocess.run([VESPER, "fmt", src], stdout=subprocess.DEVNULL, check=True, timeout=30)
            subprocess.run([VESPER, "check", src], stdout=subprocess.DEVNULL, check=True, timeout=60)
            emitted[path] = src.read_bytes()
    return emitted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    for path, data in generate(build("nucleus/forge", component=True)).items():
        if args.write:
            path.write_bytes(data)
        require(path.read_bytes() == data, f"stale Forge output {path}")
        print(f"verified {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

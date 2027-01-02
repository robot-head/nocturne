"""Build the raw T8132 payload and boot the same capsule pair on a relocated virt board."""
from hashlib import sha256
import os
import re
import shlex
import shutil
import struct
import subprocess

from apple_boot import APPLE, TEST, compile_stage1
from apple_fast import instructions
from capsule import TARGETS, pair
import ports
from rv64 import require

LOW = 0x46004000
HIGH = 0x1000004000
SIZE = 0x4c0000
COMMANDS = (b'prism sysinfo\nframe put "evening star"\nprism vscan e\nframe unmap\n'
            b'prism vscan e\nframe map\nprism vscan e\nexit\n')


def check_sprr(obj, hardware):
    ops = [word for _, word in instructions(obj.read_bytes())]
    # Both paths install and read back the same EL1 mask. These MOVZ
    # and MOVK immediates must agree with SPRR_KERNEL in the Vesper model.
    require(sum((a, b) == (0xd2860009, 0xf2c42009) for a, b in zip(ops, ops[1:])) == 2,
            "SPRR kernel mask changed")
    writes = [i for i, word in enumerate(ops) if word & 0xfffff000 == 0xd51ef000]
    if hardware:
        require([ops[i] for i in writes] == [0xd51ef109, 0xd51ef1bf, 0xd51ef1c9, 0xd51ef1a0]
                and all(ops[i+1] == 0xd5033fdf for i in writes)
                and ops.count(0xd53ef1ca) == 2 and ops.count(0xd53ef1a0) == 1,
                "unexpected Apple permission register access")
    else:
        require(not writes and not any(op & 0xfffff000 == 0xd53ef000 for op in ops),
                "Apple register in the QEMU permission fixture")


def link(work, units, profile, loader, *, sprr=False):
    """Only the hardware version contains the Samsung UART and AIC paths."""
    obj, _, cc, _ = units
    flags = ["-mno-outline-atomics", "-fno-pic"]
    if profile != "t8132":
        flags.append("-DNOCTURNE_M4_VIRT")
    if profile == "virt-el2":
        flags.append("-DNOCTURNE_TEST_EL2")
    objects = []
    name = profile + ("-sprr" if sprr else "")
    sources = [APPLE/"payload.S", APPLE/"payload.c", APPLE/"fiq.S", APPLE/"aic.c",
               APPLE/"fast.c", APPLE/"fast-ipi.S" if profile == "t8132" else TEST/"fast-timer.S"]
    if sprr:
        flags.append("-DNOCTURNE_SPRR")
        sources.append(APPLE/"sprr.S")
    for src in sources:
        output = work/f"{name}-{src.name}.o"
        subprocess.run([*cc, *flags, "-c", src, "-o", output], check=True)
        if src.name == "sprr.S":
            check_sprr(output, profile == "t8132")
        objects.append(output)

    text, peer = (loader.call("capsule", TARGETS["aarch64"][0], (work/f"{task}.elf").read_bytes())
                  for task in ("user", "worker"))
    image = work/f"{name}.elf"
    ports.link(work, "aarch64", image, work/"board.o", False, pair(work), text, peer,
               arm16=True, entry_objects=[*objects, obj], apple=profile, sprr=sprr)
    require(not subprocess.check_output(["nm", "-u", image]).strip(), "unresolved m1n1 imports")
    segments, end = ports.segments_for(image, "aarch64", True, True)
    start = segments[0][0]
    require(end-start == SIZE and all(pa % 16384 == 0 for pa, _ in segments),
            "invalid raw Arm layout")
    raw = bytearray(SIZE)
    for pa, payload in segments:
        raw[pa-start:pa-start+len(payload)] = payload
    require(raw[0x180000:0x2c0000] == (work/"user.bin").read_bytes() and
            raw[0x380000:] == (work/"worker.bin").read_bytes() and
            not any(raw[0x2c0000:0x380000]), "m1n1 capsule padding or content changed")
    path = image.with_suffix(".bin")
    path.write_bytes(raw)
    return path


def fixture(work, units, base, *, damaged=False):
    _, adapter, cc, ld = units
    flags = [f"-DRAW_BASE={base:#x}UL"]
    if base == HIGH:
        flags.append("-DRAM_BYTES=0x1000000000UL")
    if damaged:
        flags.append("-DDAMAGE_ARENA")
    objects = []
    for name in ("start.S", "fixture.c"):
        output = work/("m1n1-"+name+".o")
        subprocess.run([*cc, *flags, "-c", TEST/name, "-o", output], check=True)
        objects.append(output)
    stage = work/("decline.elf" if damaged else "m1n1.elf")
    subprocess.run([*ld, "-static", "-z", "max-page-size=4096", "-T", TEST/"stage.ld",
                    *objects, adapter, "-o", stage], check=True)
    return stage


def command(stage, raw, base):
    # A sparse bank exercises PA[36] without allocating 64 GiB on the host.
    machine = "virt,gic-version=3"
    memory = ["-m", "128M"]
    if base == HIGH:
        machine += ",virtualization=on,memory-backend=ram"
        memory = ["-object", "memory-backend-ram,id=ram,size=64G,reserve=off", "-m", "64G"]
    return ["qemu-system-aarch64", "-machine", machine, "-cpu", "max,cntfrq=24000000",
            *memory, "-smp", "1", "-display", "none", "-monitor", "none", "-nic", "none",
            "-chardev", "stdio,id=terminal,signal=off", "-serial", "chardev:terminal",
            "-kernel", str(stage), "-device", f"loader,file={raw},addr={base:#x},force-raw=on"]


def boot(work, stage, raw, base, *, refusal=None, sprr=False, dropped=False):
    trace = work/"m1n1.trace"
    # Relative paths also handle commas in a checkout's name.
    args = command(stage.name, raw.name, base)
    args[0] = os.environ.get("QEMU_AARCH64", args[0])
    result = subprocess.run([*args, "-d", "int,guest_errors", "-D", trace.name], cwd=work,
                            input=COMMANDS, stdout=subprocess.PIPE, timeout=40, check=True)
    log = trace.read_text()
    text = result.stdout
    require(all(x.startswith(("Taking exception ", "...", "Exception return "))
                for x in log.splitlines()), "unexpected device error in the m1n1 fixture")
    if refusal is not None:
        require(text == b"!" and "to AArch64 EL0" not in log,
                f"failed to reject {refusal} before user mode")
        print(f"m1n1 refused {refusal} before EL0")
        return
    require((b"Isolation  SPRR fixture\n" in text) == sprr, "unexpected SPRR state")
    if dropped:
        require(text.endswith(b"Isolation  SPRR fixture\n!") and "to AArch64 EL0" not in log,
                "lost permission update reached EL0")
        print("m1n1 declined a missing SPRR mask write before EL0")
        return
    require(b"AArch64 EL1  m1n1 fixture\nTranslation  TG0=16KiB" in text and
            b"vesh @ m1n1  wallet " in text and b"init@nocturne-m1n1\n" in text and
            b"Nucleus:  Vesper  16 KiB pages\n" in text and
            b"Selector: 129\n" in text and text.count(b"matches=2 0 2\n") == 2 and
            b"frame unavailable\n" in text and text.endswith(b"Nucleus  donation retired\n"),
            f"raw console session failed at {base:#x}: {text[-200:]!r}")
    events = re.findall(r"Taking exception \d+ \[([^]]+)\]", log)
    power = "Secure Monitor Call" if base == HIGH else "Hypervisor Call"
    require(set(events) == {"SVC", "FIQ", power} and events.count(power) == 1
            and ("EL2 to AArch64 EL1" in log) == (base == HIGH)
            and "from EL0 to EL1" in log and "handled as PSCI" in log,
            "unexpected exception or entry level in the m1n1 fixture")
    nested = b"ZT0 restored" in text
    ports.supervisor_events(log, nested, "FIQ")
    require(events.count("FIQ") > int(nested), "missing FIQ from EL0")
    tiles = "ZT0 restored" if nested else "SME2 unavailable"
    overlay = "SPRR fixture" if sprr else "standard pages"
    print(f"m1n1 console at {base:#x} passed FIQ, Vesh, worker and frame retirement ({tiles}, {overlay})")
    return text


def permission_checks(work, stage, raw):
    """Run only on the low relocation with its synthetic register bank."""
    data = bytearray(raw.read_bytes())
    bank = struct.pack("<5Q", 0x610f0520, 0, 0, 0, 0)
    require(data.count(bank) == 1, "expected a single register fixture")
    start = data.index(bank)
    test = work/"sprr-registers.bin"
    for index, value, reason in ((0, 0x410f0520, "non-Apple MIDR"),
                                 (0, 0x610f0220, "unsupported Apple part"),
                                 (1, 1, "active GXF"), (2, 1, "active SPRR"),
                                 (2, 0x10, "locked permissions"), (0, 0x610f0530, None)):
        registers = data.copy()
        struct.pack_into("<Q", registers, start+index*8, value)
        test.write_bytes(registers)
        boot(work, stage, test, LOW, refusal=reason, sprr=True)
    # Remove the fixture-only shadow store in a disposable test image.
    sequence = struct.pack("<III", 0xf9001220, 0xd5033fdf, 0xd65f03c0)
    require(data.count(sequence) == 1, "expected a single fixture store, ISB and RET")
    struct.pack_into("<I", data, data.index(sequence), 0xd503201f)
    out = raw.with_name("no-mask.bin")
    out.write_bytes(data)
    boot(work, stage, out, LOW, sprr=True, dropped=True)


def portable(work, folder, loader):
    """Only export QEMU objects, with the actual relative-path launch command."""
    units = compile_stage1(work)
    # Check that the genuine register adapter still links. It must
    # never be used as a virt image or included in the QEMU archive.
    link(work, units, "t8132", loader, sprr=True)
    stage = fixture(work, units, LOW)
    script = folder/"boot-m1n1.sh"
    first = folder/"m1n1-fixture.elf"
    shutil.copyfile(stage, first)
    files = [first, script]
    commands = {}
    for sprr in (False, True):
        suffix = "-sprr" if sprr else ""
        raw = link(work, units, "virt", loader, sprr=sprr)
        log = boot(work, stage, raw, LOW, sprr=sprr)
        if sprr:
            permission_checks(work, stage, raw)
        else:
            boot(work, fixture(work, units, LOW, damaged=True), raw, LOW, refusal="a 2 MiB arena")
        second = folder/f"m1n1-virt{suffix}.bin"
        shutil.copyfile(raw, second)
        transcript = folder/f"session-m1n1{suffix}.txt"
        transcript.write_bytes(log)
        files.extend((second, transcript))
        commands[sprr] = shlex.join(command(first.name, second.name, LOW))
    script.write_text('#!/bin/sh\nset -eu\ncd -P "$(dirname "$0")"\n'
                      'if [ "$#" -eq 0 ]; then\n  exec '+commands[False]+'\n'
                      'elif [ "$#" -eq 1 ] && [ "$1" = --sprr ]; then\n  exec '+commands[True]+'\n'
                      'fi\necho "usage: sh boot-m1n1.sh [--sprr]" >&2\nexit 2\n')
    script.chmod(0o755)
    return files


def export(work, folder, loader):
    units = compile_stage1(work)
    verified = []
    for sprr in (False, True):
        production = link(work, units, "t8132", loader, sprr=sprr)
        for base, profile in ((LOW, "virt"), (HIGH, "virt-el2")):
            raw = link(work, units, profile, loader, sprr=sprr)
            stage = fixture(work, units, base)
            transcript = boot(work, stage, raw, base, sprr=sprr)
            if base == LOW:
                if sprr:
                    permission_checks(work, stage, raw)
                else:
                    boot(work, fixture(work, units, base, damaged=True), raw, base,
                         refusal="a 2 MiB arena")
        verified.append(("-sprr" if sprr else "", production, transcript))
    folder.mkdir(parents=True, exist_ok=True)
    sums = []
    for suffix, source, transcript in verified:
        output = folder/f"nocturne-m4{suffix}.bin"
        shutil.copyfile(source, output)
        (folder/f"session-virt{suffix}.txt").write_bytes(transcript)
        digest = sha256(output.read_bytes()).hexdigest()
        sums.append(f"{digest}  {output.name}\n")
        print(f"{digest}  {output}")
    (folder/"SHA256SUMS").write_text("".join(sums))
    print("Experimental T8132 payloads for an authenticated m1n1 handoff. Traces use QEMU virt.")

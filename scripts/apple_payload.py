"""Build the raw T8132 payload and boot the same capsule pair on a relocated virt board."""
from hashlib import sha256
import os
import re
import shlex
import shutil
import subprocess

from apple_boot import APPLE, TEST, compile_stage1
from capsule import TARGETS, pair
import ports
from rv64 import require

LOW = 0x46004000
HIGH = 0x1000004000
SIZE = 0x4c0000
COMMANDS = (b'prism sysinfo\nframe put "evening star"\nprism vscan e\nframe unmap\n'
            b'prism vscan e\nframe map\nprism vscan e\nexit\n')


def link(work, units, profile, loader):
    """Only the hardware version contains the Samsung UART and AIC paths."""
    obj, _, cc, _ = units
    flags = ["-mno-outline-atomics", "-fno-pic"]
    if profile != "t8132":
        flags.append("-DNOCTURNE_M4_VIRT")
    if profile == "virt-el2":
        flags.append("-DNOCTURNE_TEST_EL2")
    objects = []
    for src in (APPLE/"payload.S", APPLE/"payload.c", APPLE/"fiq.S", APPLE/"aic.c",
                APPLE/"fast.c", APPLE/"fast-ipi.S" if profile == "t8132" else TEST/"fast-timer.S"):
        output = work/f"{profile}-{src.name}.o"
        subprocess.run([*cc, *flags, "-c", src, "-o", output], check=True)
        objects.append(output)

    text, peer = (loader.call("capsule", TARGETS["aarch64"][0], (work/f"{name}.elf").read_bytes())
                  for name in ("user", "worker"))
    image = work/f"{profile}.elf"
    ports.link(work, "aarch64", image, work/"board.o", False, pair(work), text, peer,
               arm16=True, entry_objects=[*objects, obj], apple=profile)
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


def boot(work, stage, raw, base, *, damaged=False):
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
    if damaged:
        require(text == b"!" and "to AArch64 EL0" not in log,
                "invalid arena reached user mode")
        print("m1n1 refused a 2 MiB arena for the 4 MiB task pair before EL0")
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
    print(f"m1n1 console at {base:#x} passed FIQ, Vesh, worker and frame retirement ({tiles})")
    return text


def portable(work, folder, loader):
    """Only export QEMU objects, with the actual relative-path launch command."""
    units = compile_stage1(work)
    raw = link(work, units, "virt", loader)
    stage = fixture(work, units, LOW)
    log = boot(work, stage, raw, LOW)
    boot(work, fixture(work, units, LOW, damaged=True), raw, LOW, damaged=True)
    script = folder/"boot-m1n1.sh"
    first, second = folder/"m1n1-fixture.elf", folder/"m1n1-virt.bin"
    shutil.copyfile(stage, first)
    shutil.copyfile(raw, second)
    transcript = folder/"session-m1n1.txt"
    transcript.write_bytes(log)
    args = command(first.name, second.name, LOW)
    script.write_text('#!/bin/sh\nset -eu\ncd -P "$(dirname "$0")"\nexec '+shlex.join(args)+'\n')
    script.chmod(0o755)
    return [first, second, transcript, script]


def export(work, folder, loader):
    units = compile_stage1(work)
    production = link(work, units, "t8132", loader)
    for base, profile in ((LOW, "virt"), (HIGH, "virt-el2")):
        raw = link(work, units, profile, loader)
        stage = fixture(work, units, base)
        transcript = boot(work, stage, raw, base)
        if base == LOW:
            boot(work, fixture(work, units, base, damaged=True), raw, base, damaged=True)
    folder.mkdir(parents=True, exist_ok=True)
    output = folder/"nocturne-m4.bin"
    shutil.copyfile(production, output)
    (folder/"session-virt.txt").write_bytes(transcript)
    digest = sha256(output.read_bytes()).hexdigest()
    (folder/"SHA256SUMS").write_text(f"{digest}  {output.name}\n")
    print(f"{digest}  {output}")
    print("Experimental T8132 payload for an authenticated m1n1 handoff. The trace uses QEMU virt.")

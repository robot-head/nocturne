"""Exercise EL1h FIQ delivery and actual SMP TLB invalidation under QEMU."""
import os
import struct
import subprocess

from rv64 import ROOT, require

APPLE = ROOT/"nucleus/apple"
TEST = ROOT/"tests/apple"


def instructions(image):
    """Offsets and opcodes in this build's executable ELF64 sections."""
    table = struct.unpack_from("<Q", image, 40)[0]
    size, count = struct.unpack_from("<HH", image, 58)
    require(size == 64 and count, "missing Arm sections")
    for i in range(count):
        flags, _, off, length = struct.unpack_from("<4Q", image, table+64*i+8)
        if flags & 4:
            require(off % 4 == length % 4 == 0, "unaligned Arm code")
            for at in range(off, off+length, 4):
                yield at, struct.unpack_from("<I", image, at)[0]


def run(image, freq, expected, *, damaged=False):
    qemu = os.environ.get("QEMU_AARCH64", "qemu-system-aarch64")
    trace = image.with_suffix(".trace")
    result = subprocess.run([qemu, "-machine", "virt,gic-version=3",
                             "-cpu", f"max,cntfrq={freq}", "-smp", "2",
                             "-m", "128M", "-nic", "none", "-monitor", "none",
                             "-nographic", "-serial", "stdio", "-kernel", image,
                             "-d", "int,guest_errors", "-D", trace],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            timeout=20, check=True)
    require(result.stdout == expected, f"FIQ console mismatch {result.stdout!r}")
    events = trace.read_text()
    require(all(line.startswith(("Taking exception ", "...", "Exception return "))
                for line in events.splitlines()), "FIQ fixture device error")
    timer = 2 if freq == 24000000 else 0
    remote = (1 if damaged else 64) if timer else 0
    require(events.count("[FIQ] on CPU 0") == timer
            and events.count("[FIQ] on CPU 1") == remote
            and events.count("...from EL1 to EL1") == timer+remote
            and events.count("handled as PSCI") == (2 if timer else 1)
            and events.count("Taking exception ") == timer+remote+(2 if timer else 1),
            "unexpected timer, remote FIQ or PSCI counts")


def exercise(work, obj, cc, ld):
    objects = []
    for src in (TEST/"fast-start.S", TEST/"fast.c", APPLE/"fiq.S",
                APPLE/"fast.c", APPLE/"fast-ipi.S"):
        out = work/f"fast-{len(objects)}.o"
        subprocess.run([*cc, "-mno-outline-atomics", "-c", src, "-o", out], check=True)
        objects.append(out)
    # The virt board substitutes only the notification/claim/EOI layer.
    # Check the real Apple system register encodings in the other object.
    apple = objects.pop()
    ops = [op for _, op in instructions(apple.read_bytes())]
    for op in (0xd51df001, 0xd51df021, 0xd51df120):
        require(ops.count(op) == 1 and ops[ops.index(op)+1] == 0xd5033fdf,
                "Apple fast IPI write or ordering changed")
    require(ops.count(0xd53df120) == 1, "missing IPI_SR read")
    image = work/"fast.elf"
    subprocess.run([*ld, "-static", "-z", "max-page-size=4096", "-T", TEST/"stage.ld",
                    *objects, obj, "-o", image], check=True)
    run(image, 48000000, b"clock denied\n")
    run(image, 24000000, b"timer 24 MHz\n64 remote replacements\n")
    # A missing invalidate must be observable on the first remap.
    raw = bytearray(image.read_bytes())
    targets = [pos for pos, op in instructions(raw) if op & ~31 == 0xd5088720]
    require(len(targets) == 1, "expected a single local VAE1")
    struct.pack_into("<I", raw, targets[0], 0xd503201f)  # NOP
    damaged = work/"no-tlbi.elf"
    damaged.write_bytes(raw)
    run(damaged, 24000000, b"timer 24 MHz\n!", damaged=True)
    print("EL1h passed 24 MHz FIQ, 64 two-core remaps and the missing-TLBI control")

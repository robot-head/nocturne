"""Board tests for timer dispatch, isolated address spaces and fault delivery."""
import shutil
import struct
import subprocess

from capsule import TARGETS, capsule, pair
from capsule_layout import CONSTANTS, ENTRY, MAX_TEXT, PAGE, PRIVATE
import ports
import rv64
from rv64 import ROOT, SPLASH, require


def reflection(work, arch, loader, boot, unmap=False):
    path = work/("revoke" if unmap else "reflect")
    path.mkdir(exist_ok=True)
    fixture = [ROOT/"tests/paired/reflect.c"]
    _, text = capsule(path, arch, None, loader, fixture, name="user", defines=["-DCLIENT"])
    _, peer = capsule(path, arch, None, loader, [*fixture, ROOT/"tests/paired/vector.S"],
                      name="worker", defines=["-DREFLECT_PROBE"] + (["-DUNMAP"] if unmap else []))
    init = pair(path)
    if arch == "riscv64":
        shutil.copyfile(work/"rv64.o", path/"rv64.o")
    for arm16 in ([False, True] if arch == "aarch64" else [False]):
        image = path/"probe.elf"
        if arch == "riscv64":
            rv64.link(path, 1, init, image, text=text, peer=peer, reflect=ENTRY)
        else:
            image = ports.link(path, arch, image, work/"board.o", False, init, text, peer,
                               reflect=ENTRY, arm16=arm16)
        trace = boot(arch, image, 1, b"")
        require(b"paired  reflection passed\n" in trace, "missing reflection reply")
        print(arch, "16K" if arm16 else "4K", "peer unmap" if unmap else "private reverse map",
              "and reflected calls passed")


def test(work, arch, harts, loader, boot, command):
    if harts == 1:
        reflection(work, arch, loader, boot)
        reflection(work, arch, loader, boot, unmap=True)
    fixture = ROOT/"tests/paired"
    for case in ("fault", "timeout", "display", "source", "inspection"):
        timeout = case == "timeout"
        keyboard = case in ("source", "inspection")
        display = case == "display" or keyboard
        path = work/case
        path.mkdir(exist_ok=True)
        flags = ["-DTIMEOUT"] if timeout else ["-DDISPLAY_PROBE"] if display else []
        task = [fixture/name for name in ("task.c", "extent.S", "vector.S")]
        if keyboard:
            flags.append("-DINSPECT_PROBE=" + ("0xa00000" if case == "source" else "0xc00000"))
        user = [*task, fixture/"window.S"] if keyboard else task
        _, text = capsule(path, arch, None, loader, user, name="user",
                          defines=[*flags, "-DCLIENT"])
        _, peer = capsule(path, arch, None, loader, [*task, fixture/"window.S"],
                          name="worker", defines=flags)
        require(min(text, peer) > MAX_TEXT-2*PAGE, "large entry test was discarded")
        raw = (path/"user.elf").read_bytes()
        # Mutate both slot boundaries and replay the superseded 1 MiB layout.
        for segment, field, value in ((1, 16, CONSTANTS-PAGE), (2, 16, PRIVATE+PAGE),
                                      (1, 16, 0x476000), (2, 16, 0x47a000),
                                      (1, 40, 0x20001), (2, 40, 0x20001)):
            changed = bytearray(raw)
            struct.pack_into("<Q", changed, 64 + segment * 56 + field, value)
            require(loader.call("capsule", TARGETS[arch][0], bytes(changed)) == 0,
                    "Astral accepted a misplaced or oversized segment")
        init = pair(path)
        image = path/"probe.elf"
        if arch == "riscv64":
            shutil.copyfile(work/"rv64.o", path/"rv64.o")
            rv64.link(path, harts, init, image, text=text, peer=peer, display=display, keyboard=keyboard)
        else:
            image = ports.link(path, arch, image, work/"board.o", False, init, text, peer,
                               display=display, keyboard=keyboard)
        if display:
            import display_session
            import guest_keyboard
            import ramfb
            bare = command(arch, image, harts)
            if keyboard:
                bare.extend(guest_keyboard.device(arch))
            denied = subprocess.run(bare, input=b"q", stdout=subprocess.PIPE, timeout=30)
            require(denied.stdout == b"!", f"{arch} entered a task without the requested display")
            args = ramfb.attach(bare)
            inspect = {0: None} if keyboard else {}
            trace, (frame,) = display_session.capture(arch, args, [(b"", b"paired  display ready\n")], b"q",
                                                       inspect=inspect)
            gradient = b"".join(b"".join(bytes((18, y, x)) for x in range(256))*4 for y in range(256))
            require(frame == gradient*2, f"{arch} incorrect display pixels")
            print(arch, case, "1024x512, private scanout and task faults passed")
            if arch != "riscv64":
                print(arch, "independent vector registers and FP controls passed")
        else:
            trace = boot(arch, image, harts, b"")
        expected = b"timer cut off worker" if timeout else b"unhandled fault closed endpoint"
        require(trace.startswith(SPLASH.read_bytes()), "paired boot did not emit splash")
        body = trace[len(SPLASH.read_bytes()):]
        require(b"paired  4 replies, private pages, window faults, preemption\npaired  " +
                expected + b"\nNucleus  donation retired\n" in body and b"!" not in body,
                f"{arch} failed isolation test, serial tail {body[-240:]!r}")
        print(arch, expected.decode())

"""Board tests for timer dispatch, isolated address spaces and fault delivery."""
import shutil
import struct

from capsule import TARGETS, capsule, pair
import ports
import rv64
from rv64 import ROOT, SPLASH, require


def test(work, arch, harts, loader, boot):
    fixture = ROOT/"tests/paired"
    for timeout in (False, True):
        path = work/("timeout" if timeout else "fault")
        path.mkdir(exist_ok=True)
        flags = ["-DTIMEOUT"] if timeout else []
        _, text = capsule(path, arch, None, loader, [fixture/"task.c", fixture/"extent.S"], name="user",
                          defines=[*flags, "-DCLIENT"])
        _, peer = capsule(path, arch, None, loader, [fixture/"task.c", fixture/"window.S", fixture/"extent.S"],
                          name="worker", defines=flags)
        require(min(text, peer) > 0x50000, "large entry test was discarded")
        raw = (path/"user.elf").read_bytes()
        # Mutate each side of the two slot boundaries independently.
        for segment, field, value in ((1, 16, 0x45f000), (2, 16, 0x465000),
                                      (1, 40, 0x4001), (2, 40, 0x4001)):
            changed = bytearray(raw)
            struct.pack_into("<Q", changed, 64 + segment * 56 + field, value)
            require(loader.call("capsule", TARGETS[arch][0], bytes(changed)) == 0,
                    "Astral accepted a misplaced or oversized segment")
        init = pair(path)
        image = path/"probe.elf"
        if arch == "riscv64":
            shutil.copyfile(work/"rv64.o", path/"rv64.o")
            rv64.link(path, harts, init, image, text=text, peer=peer)
        else:
            image = ports.link(path, arch, image, work/"board.o", False, init, text, peer)
        trace = boot(arch, image, harts, b"")
        expected = b"timer cut off worker" if timeout else b"unhandled fault closed endpoint"
        body = trace[len(SPLASH.read_bytes()):]
        require(b"paired  4 replies, private pages, window faults, preemption\npaired  " +
                expected + b"\nNucleus  donation retired\n" in body and b"!" not in body,
                f"{arch} failed isolation test, serial tail {body[-240:]!r}")
        print(arch, expected.decode())

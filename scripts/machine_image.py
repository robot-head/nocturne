"""Verify the complete boot image, including both embedded task images."""
from functools import lru_cache
from pathlib import Path

from capsule import TARGETS
import local_library
from rv64 import require


@lru_cache(maxsize=1)
def verifier():
    return local_library.load("astral/machine", "machine", {
        "service": ("bytes",),
        "text": ("u64", "bytes", "bytes", "bytes", "bytes"),
        "authority": ("u64", "u64", "u64"),
        "profile": ("u64", "u64", "u64", "u64"),
    }, ("astral/loader", "astral", "nucleus"))


def validate(arch, board, client, worker, flat=b""):
    count = verifier().call("text", TARGETS[arch][0], board, client, worker, flat)
    require(count > 0, f"{arch} board and capsule images disagree")
    return count


def inspect(work, arch, image):
    work = Path(work)
    elf = image.with_suffix(".elf")
    return validate(arch, elf.read_bytes(), (work/"user.elf").read_bytes(),
                    (work/"worker.elf").read_bytes(), image.read_bytes() if arch == "x86_64" else b"")


THEOREMS = tuple("Machine."+name for name in (
    "parameters", "bothPrincipals", "explicitBoot", "diskDma", "diskless",
    "brokerAccess", "brokerGrant", "brokerDma", "originChange",
    "screenAccess", "displayGrant", "displayDma", "vectorState", "screenChange",
    "keyboardAccess", "keyboardGrant", "keyboardDisplay", "keyboardChange",
    "boardInterface", "noExtraHarts",
    "diskRead", "diskWrite", "noImplicitWrite", "privateClient", "clearedGap",
    "privateWorker", "taskEquality", "currentOnly", "rollbackRechecks",
    "serviceChange", "serviceAuthority",
    "firmwareTarget", "firmwareChange",
))


def certify():
    from proof_closure import certify as replay
    return replay("Machine", THEOREMS, large=True)

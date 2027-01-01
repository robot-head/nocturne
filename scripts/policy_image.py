"""Reproduce a policy with the certified backend and inspect the sealed image."""
from functools import lru_cache
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from astral_fault import ARCH
from castore_hash import digest
import local_library
from policy_model import source
from rv64 import VESPER, require

TARGETS = {"rv64": "riscv64", "aarch64": "aarch64", "x86_64": "x86_64"}
BASE = 0x400000
START = 128


@lru_cache(maxsize=1)
def seal():
    return local_library.load("astral/seal", "seal", {
        "text": ("u64", "bytes"), "frames": ("bytes",),
    }, ("astral", "nucleus"))


def text_id(data, arch):
    require(arch in TARGETS, "unknown policy target")
    count = seal().call("text", ARCH[arch], data)
    require(count > 0 and count+START == len(data), "invalid verified-code image")
    return digest(data[START:])


def verified_build(model, arch):
    """The compiler validates its own range certificate before writing output."""
    cli = shutil.which(VESPER)
    if cli is None:
        raise FileNotFoundError("Vesper compiler unavailable")
    require(arch in TARGETS, "unknown policy target")
    with TemporaryDirectory() as tmp:
        path = Path(tmp)
        src = path/"policy.ves"
        src.write_bytes(source(model))
        target = TARGETS[arch]+"-unknown-linux-gnu"
        args = [cli, "build", "policy.ves", "--codegen", "verified",
                "--target", target, "-o", "policy.elf"]
        subprocess.run(args, cwd=path, capture_output=True, check=True, timeout=180,
                       env=dict(os.environ, VESPER_VERIFIED_PROTOCOL="words"))
        image = (path/"policy.elf").read_bytes()
        return image, text_id(image, arch)


def check_image(model, arch, data, locked):
    """The lock covers text. Byte equality also authenticates headers and padding."""
    require(text_id(data, arch) == locked, "ELF text differs from lock")
    expected, identifier = verified_build(model, arch)
    require(identifier == locked and data == expected, "code generation evidence does not match")

"""Lower, seal, prove and run bounded integer Wasm through Vesper's verified backend."""
from dataclasses import dataclass, field
from functools import lru_cache
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory

from blake3 import blake3

from astral_fault import ARCH
import local_library
from policy_image import TARGETS
from rv64 import VESPER
from wasm_lower import translate
from wasm_plan import Limits, Plan, plan, require
import wasm_proof

HOST = {"riscv64": "rv64", "amd64": "x86_64", "arm64": "aarch64"}.get(platform.machine(), platform.machine())
TRAPS = ("ok", "fuel", "unreachable", "memory", "division by zero", "overflow",
         "write quota", "indirect call")


@dataclass(frozen=True)
class Task:
    binary: bytes = field(repr=False)
    export: str = "main"
    args: tuple = ()
    arch: str = HOST
    limits: Limits = Limits()


@dataclass(frozen=True)
class Execution:
    status: str
    value: int | None
    remaining: int | None
    arch: str
    module: str
    source: str
    image: str
    receipt: wasm_proof.Receipt


@dataclass(frozen=True, repr=False)
class Build:
    module: Plan
    arch: str
    source: str
    binary: bytes
    identity: bytes


@lru_cache(maxsize=1)
def seal():
    return local_library.load("lumen/image", "guest", {"inspect": ("u64", "bytes")},
                              ("astral", "nucleus"))


def inspect(arch, image):
    require(arch in ARCH and type(image) is bytes)
    size = seal().call("inspect", ARCH[arch], image)
    require(size and len(image)-size in (128, 256))
    return size


def _compile(task):
    require(type(task) is Task and task.arch in TARGETS)
    module = plan(task.binary, task.limits)
    source = translate(module, task.export, task.args)
    compiler = shutil.which(VESPER)
    if not compiler:
        raise FileNotFoundError("Vesper compiler unavailable")
    with TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path/"guest.ves").write_bytes(source)
        target = TARGETS[task.arch]+"-unknown-linux-gnu"
        command = [Path(compiler).resolve(), "build", "guest.ves", "--codegen", "verified",
                   "--target", target, "-o", "guest.elf"]
        result = subprocess.run(command, cwd=path, env=dict(os.environ, VESPER_VERIFIED_PROTOCOL="words"),
                                capture_output=True, stdin=subprocess.DEVNULL, timeout=180)
        require(result.returncode == 0 and b"verified codegen" in result.stdout)
        image = (path/"guest.elf").read_bytes()
        size = inspect(task.arch, image)
        require(f"{size} bytes of code)".encode() in result.stdout)
        stamp = blake3(source)
        identity = blake3(b"Nocturne/VerifiedWasm/v1\0"+stamp.digest()+blake3(image).digest()).digest()
        return Build(module, task.arch, stamp.hexdigest(), image, identity)


def _run(build, receipt):
    require(receipt.binding == wasm_proof.binding(build.module, build.identity).hex())
    require(receipt.evidence.closure.controls == 42)
    image = blake3(build.binary).digest()
    require(blake3(b"Nocturne/VerifiedWasm/v1\0"+bytes.fromhex(build.source)+image).digest() == build.identity)
    # Only locally compiled bytes enter this directory. No deserialize path
    # exists for an ELF, native cache or certificate supplied by a publisher.
    with TemporaryDirectory() as tmp:
        executable = Path(tmp)/"guest"
        with executable.open("xb") as stream:
            stream.write(build.binary)
        executable.chmod(0o500)
        cmd = [executable]
        if build.arch != HOST:
            emu = shutil.which("qemu-"+TARGETS[build.arch])
            if emu is None:
                raise FileNotFoundError("target user-mode emulator unavailable")
            cmd.insert(0, Path(emu).resolve())
        result = subprocess.run(cmd, cwd=tmp, env={}, stdin=subprocess.DEVNULL, close_fds=True,
                                capture_output=True, timeout=15)
    require(result.returncode == 0 and len(result.stdout) == 24 and not result.stderr)
    status, value, remaining = struct.unpack("<3Q", result.stdout)
    require(status < len(TRAPS) and remaining <= build.module.limits.fuel)
    require(status == 0 or (value, remaining) == (0, 0))
    return Execution(TRAPS[status], None if status else value, None if status else remaining,
                     build.arch, build.module.digest, build.source, image.hex(), receipt)


@dataclass(frozen=True, repr=False)
class Prepared:
    """Supervisor state only. Never restored or supplied by a guest."""
    build: Build
    receipt: wasm_proof.Receipt

    def execute(self):
        return _run(self.build, self.receipt)


def prepare_all(tasks):
    """No guest runs while other entries are being checked."""
    require(type(tasks) in (list, tuple) and 1 <= len(tasks) <= 32)
    compiled = tuple(map(_compile, tasks))
    receipts = wasm_proof.replay_all([(b.module, b.identity) for b in compiled])
    require(len(receipts) == len(compiled))
    require(all(r.binding == wasm_proof.binding(b.module, b.identity).hex()
                for b, r in zip(compiled, receipts, strict=True)))
    return tuple(Prepared(b, receipt) for b, receipt in zip(compiled, receipts, strict=True))


def run_all(tasks):
    return tuple(ready.execute() for ready in prepare_all(tasks))


def run(binary, export="main", args=(), arch=HOST, limits=Limits()):
    return run_all([Task(binary, export, args, arch, limits)])[0]

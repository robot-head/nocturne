"""Closed machine generations. No package-supplied code runs at build time."""
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import stat
import struct
from tempfile import TemporaryDirectory

from astral_fault import ARCH
from astral_manifest import caps, check, load
import astral_receipt
from castore import Archive, encode
from castore_hash import digest
import machine_image
from rv64 import ROOT

MODEL = "serial-machine-v1"
TARGET = {"rv64": "riscv64", "aarch64": "aarch64", "x86_64": "x86_64"}
GRANTS = ("diskless", "read", "write")
BOARD = ("board.elf", "volume-ro.elf", "volume-rw.elf")
# Display, broker, closed Vesh service, keyboard and UEFI use bits 0..4.
RECIPE = struct.Struct("<8sBBBB20s")
ASSETS = ROOT/"vesperglass/terminal/data"
# The flat x86 Multiboot file includes the full two-MiB kernel region.
MAX_IMAGE = 0x540000


@dataclass(frozen=True)
class Plan:
    arch: str
    harts: int
    access: int
    display: bool = False
    origin: str | None = None
    service: bytes | None = field(default=None, repr=False)
    keyboard: bool = False
    firmware: bool = False

    def worker(self):
        if self.service is not None:
            from service_note import decode
            return decode(self.service)

    @property
    def features(self):
        check(type(self.display) is bool and type(self.keyboard) is bool and type(self.firmware) is bool)
        check(not self.keyboard or self.display, "keyboard requires a display")
        if self.origin is not None:
            from lumen_origin import parse_url, loopback, public_host
            check(type(self.origin) is str and 0 < len(self.origin) <= 256, "invalid broker origin")
            site = parse_url(self.origin, origin=True)
            check(site.origin == self.origin and (loopback(site) or (site.secure and public_host(site))),
                  "machine requires a canonical public HTTPS or loopback origin")
        return (int(self.display) | (2 if self.origin is not None else 0)
                | (4 if self.worker() else 0) | (8 if self.keyboard else 0)
                | (16 if self.firmware else 0))

    @property
    def mask(self):
        check(self.arch in TARGET and type(self.harts) is int and 1 <= self.harts <= 4
              and type(self.access) is int and self.access in range(3))
        required = machine_image.verifier().call("profile", ARCH[self.arch], self.harts,
                                                 self.access, self.features)
        check(required, "unsupported machine configuration")
        return required

    @property
    def target(self):
        return TARGET[self.arch]

    @property
    def loader(self):
        return b"board.bin" if self.arch == "x86_64" else b"board.elf"

    def encode(self):
        revision = bytes.fromhex((ROOT/"tools/vesper.rev").read_text().strip())
        check(len(revision) == 20 and self.mask)
        return RECIPE.pack(b"NSERIAL1", ARCH[self.arch], self.harts, self.access, self.features, revision)


@dataclass(frozen=True)
class Images:
    board: bytes
    client: bytes
    worker: bytes
    flat: bytes = b""
    efi: bytes = b""

    def files(self):
        images = [(b"board.elf", self.board), (b"user.elf", self.client), (b"worker.elf", self.worker)]
        if self.flat:
            images.append((b"board.bin", self.flat))
        if self.efi:
            images.append((b"BOOTX64.EFI", self.efi))
        return tuple(images)

    def text_id(self, plan):
        size = machine_image.validate(plan.target, self.board, self.client, self.worker, self.flat)
        return digest(self.board[4096:4096+size])


def _read(directory, name):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as src:
        info = os.fstat(fd)
        check(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX_IMAGE)
        data = src.read(MAX_IMAGE+1)
        check(len(data) == info.st_size)
        return data


def files(plan, images):
    """Canonical inputs. Neither file paths nor build arguments come from the archive."""
    requested = plan.mask
    check(plan.firmware == bool(images.efi), "incorrect UEFI loader selection")
    if plan.firmware:
        from uefi import inspect
        inspect(images.efi)
    lock = "".join(f'"{path.decode()}" = "{digest(data).hex()}"\n' for path, data in images.files())
    manifest = f"""[package]
name = "@nocturne/serial"
version = "0.1.0"
edition = "2026"
capability_ceiling = {json.dumps(caps(requested))}

[astral]
kind = "kernel"
arch = "{plan.arch}"
entry = "board.elf"
startup = [0]
"""
    pinned = f"""format = 1

[files]
{lock}
[proof]
model = "{MODEL}"
text = "{images.text_id(plan).hex()}"
"""
    board = "rv64" if plan.arch == "rv64" else "board"
    # Fail early on a mismatched export. Only rebuilding the complete machine
    # can establish that the signed grant is the one compiled into the board.
    check(images.client.count((ASSETS/"atlas.bin").read_bytes()) == int(plan.display),
          "client display setting differs from the requested profile")
    names = (board, "bootsh", "worker")
    if plan.firmware:
        names += ("boot",)
    art = ()
    if plan.display:
        names += ("screen", "monitor")
        art = ((b"FONT.txt", 1, (ASSETS/"FONT.txt").read_bytes()),)
    if plan.keyboard:
        names += ("keyboard",)
    if plan.origin is not None:
        names += ("nic",)
        art += ((b"origin.v1", 1, plan.origin.encode("ascii")),)
    if plan.service is not None:
        art += ((b"service.v1", 1, plan.service),
                (b"Reduction.lean", 1, (ROOT/"proofs/Reduction.lean").read_bytes()))
    return (
        (b"Loom.toml", 1, manifest.encode()),
        (b"Loom.lock", 1, pinned.encode()),
        (b"machine.v1", 1, plan.encode()),
        (b"Machine.lean", 1, (ROOT/"proofs/Machine.lean").read_bytes()),
        (b"machine.ves", 1, (ROOT/"astral/machine/src/lib.ves").read_bytes()),
        (b"projection.vrwc", 1, astral_receipt.issue()),
        *((f"{name}.json".encode(), 1, (ROOT/"nucleus/abi"/f"{name}.json").read_bytes())
          for name in names),
        *art,
        *((path, 5, raw) for path, raw in images.files()),
    )


def build(directory, plan):
    """Sign only the fixed set of board and task files from a console export."""
    check(not plan.firmware, "UEFI profiles require a fresh source build")
    check(plan.origin is None, "network profiles require a fresh source build")
    check(plan.service is None, "compiled services require a fresh source build")
    check(plan.mask)
    board = BOARD[plan.access]
    flat = _read(directory, board.removesuffix(".elf")+".bin") if plan.arch == "x86_64" else b""
    images = Images(_read(directory, board), _read(directory, "user.elf"),
                    _read(directory, "worker.elf"), flat)
    return _archive(plan, images)


def build_local(plan):
    """Bind a locally built set of closed inputs without opening a network connection."""
    check(plan.mask)
    return _archive(plan, _rebuild(plan))


def _archive(plan, images):
    archive = Archive(encode(files(plan, images)))
    load(archive).verify_files(archive)
    return archive


def read_plan(package, arch):
    item = package.manifest
    check(item.kind == "kernel" and item.model == MODEL and item.arch == arch
          and item.entry == b"board.elf" and not item.edges and not item.stubs
          and package.tree.index.root == item.root, "not a closed serial machine")
    data = package.tree.read(b"machine.v1", limit=RECIPE.size)
    check(len(data) == RECIPE.size)
    _, _, harts, access, features, _ = RECIPE.unpack(data)
    check(features <= 31, "unknown machine features")
    check(bool(features & 16) == (b"BOOTX64.EFI" in package.tree.index.entries),
          "inconsistent UEFI loader selection")
    check(bool(features & 8) == (b"keyboard.json" in package.tree.index.entries),
          "inconsistent keyboard grant")
    check(bool(features & 2) == (b"origin.v1" in package.tree.index.entries),
          "inconsistent network grant")
    site = package.tree.read(b"origin.v1", limit=256).decode("ascii") if features & 2 else None
    check(bool(features & 4) == (b"service.v1" in package.tree.index.entries),
          "inconsistent service selection")
    service = None
    if features & 4:
        from service_note import MAX_SIZE
        service = package.tree.read(b"service.v1", limit=MAX_SIZE)
    plan = Plan(arch, harts, access, bool(features & 1), site, service, keyboard=bool(features & 8),
                firmware=bool(features & 16))
    check(plan.encode() == data and plan.mask == item.identity.cbom,
          "machine target, toolchain or authority mismatch")
    return plan


def _rebuild(plan):
    # Use the local checkout, compiler and foreign interfaces. No package
    # file is put in a source directory or interpreted as a link option.
    from boot_abi import verify
    from console_boot import build as compile_machine
    from native import Library
    with TemporaryDirectory() as temp:
        base = Path(temp)
        work = base/"board"
        loader = Library(ROOT/"astral/loader", base, "check", {"capsule": ["u64", "bytes"]},
                         quiet=True)
        grant = (False, "volume-ro", "volume-rw")[plan.access]
        boot = compile_machine(work, plan.target, plan.harts, loader, disk=grant, quiet=True,
                               display=plan.display, network=plan.origin is not None, service=plan.worker(),
                               keyboard=plan.keyboard, firmware=plan.firmware)
        verify(work, plan.target, quiet=True)
        efi = b""
        if plan.firmware:
            from uefi import install
            app, _ = install(work, boot, base/"esp")
            efi = app.read_bytes()
        return Images((work/"board.elf").read_bytes(), (work/"user.elf").read_bytes(),
                      (work/"worker.elf").read_bytes(), boot.read_bytes() if plan.arch == "x86_64" else b"", efi)


@dataclass(frozen=True)
class Machine:
    root: bytes
    plan: Plan
    image: bytes
    text: bytes
    proof: object
    reduction: dict | None = None
    efi: bytes = field(default=b"", repr=False)

    def summary(self):
        return dict(root=self.root.hex(), arch=self.plan.arch, harts=self.plan.harts,
                    access=GRANTS[self.plan.access], display=self.plan.display, keyboard=self.plan.keyboard,
                    uefi=self.plan.firmware,
                    origin=self.plan.origin, text=self.text.hex(),
                    service=digest(self.plan.service).hex() if self.plan.service else None,
                    reduction=self.reduction,
                    theorems=self.proof.audit.theorems, kernel=self.proof.closure.kernel,
                    checked=self.proof.closure.checked, controls=self.proof.closure.controls)


def verify_inputs(package, arch, ceiling, checkpoint=lambda: None):
    """Check the full signed input set before invoking the compiler or prover."""
    plan = read_plan(package, arch)
    tree = package.tree
    item = package.manifest
    proof = tree.read(b"projection.vrwc", limit=astral_receipt.MAX_CERT)
    astral_receipt.replay(proof, item.identity.cbom, ceiling)

    def read(name):
        return tree.read(name, limit=MAX_IMAGE, checkpoint=checkpoint)

    images = Images(read(b"board.elf"), read(b"user.elf"), read(b"worker.elf"),
                    read(b"board.bin") if arch == "x86_64" else b"",
                    read(b"BOOTX64.EFI") if plan.firmware else b"")
    expected = files(plan, images)
    check(len(tree.index.entries) == len(expected), "unexpected machine inputs")
    for name, mode, data in expected:
        checkpoint()
        row = tree.index.entries.get(name)
        check(row and row.mode == mode and row.size == len(data))
        if mode == 5:
            check(digest(data) == item.files.get(name))
        else:
            check(read(name) == data, "machine derivation changed")
    return plan, images


def reproduce(package, arch, ceiling, checkpoint):
    plan, signed = verify_inputs(package, arch, ceiling, checkpoint)
    checkpoint()
    check(_rebuild(plan) == signed, "local machine build differs from the signed images")
    checkpoint()
    proof = machine_image.certify()
    checkpoint()
    reduction = None
    if plan.service is not None:
        from reduction_proof import verify
        reduction = verify(plan.worker())
        checkpoint()
    image = signed.flat if arch == "x86_64" else signed.board
    return Machine(package.manifest.root, plan, image, package.manifest.text, proof, reduction, signed.efi)


def active(store, requested, checkpoint=lambda: None):
    """Only a fresh decision for this exact root, epoch and grant permits boot."""
    with store._lock:
        package = store.package("current")
        plan = read_plan(package, store.arch)
        check(plan == requested, "requested machine, display, keyboard, service, broker or volume rights differ from the selected profile")
        current = store.profiles["system"]
        prior, evidence = store._admissions.get("system", (None, None))
        if prior != current or not evidence or not evidence.machine:
            store.activate(current.current, expected=current.epoch, checkpoint=checkpoint)
            prior, evidence = store._admissions["system"]
        machine = evidence.machine
        check(machine and prior == current and machine.plan == requested
              and machine.root == package.manifest.root)
        # Read through the immutable VPKG page index once more at launch.
        # The temporary boot file will contain exactly this checked byte string.
        image = package.tree.read(plan.loader, limit=MAX_IMAGE, checkpoint=checkpoint)
        check(machine.image == image, "changed active boot image")
        checkpoint()
        check(store.profiles["system"] == current, "selection changed before boot")
        if requested.firmware:
            from efi_disk import assemble
            loader = package.tree.read(b"BOOTX64.EFI", limit=48*1024, checkpoint=checkpoint)
            check(loader and loader == machine.efi, "changed UEFI loader")
            check(store.profiles["system"] == current, "selection changed during UEFI launch")
            return assemble(loader, image)
        return image

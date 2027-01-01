"""Closed, reproducible graft derivations. A publisher cannot supply a compiler hook."""
from dataclasses import dataclass

from astral_manifest import BITS, ISA, SLOTS, check, load
import astral_receipt
from castore import Archive, encode
from castore_hash import digest
from policy_image import check_image, verified_build
from policy_model import PREFERENCE, PROOFS, source


@dataclass(frozen=True)
class Policy:
    root: bytes
    model: str
    slot: str
    arch: str
    text: bytes
    image: bytes

    @property
    def preference(self):
        return PREFERENCE[self.model]


def files(slot, model, arch, image, text, proof):
    check(slot in SLOTS and model in PREFERENCE and arch in ISA)
    metadata = f"""[package]
name = "@nocturne/{slot.lower()}"
version = "0.1.{PREFERENCE[model]}"
edition = "2026"
capability_ceiling = ["{slot}"]

[astral]
kind = "graft"
slot = "{slot}"
arch = "{arch}"
entry = "policy.elf"
startup = [0]
"""
    lock = f"""format = 1

[files]
"policy.elf" = "{digest(image).hex()}"

[proof]
model = "{model}"
text = "{text.hex()}"
"""
    return (
        (b"Loom.toml", 1, metadata.encode("ascii")),
        (b"Loom.lock", 1, lock.encode("ascii")),
        (b"policy.ves", 1, source(model)),
        (b"Policy.lean", 1, PROOFS.read_bytes()),
        (b"projection.vrwc", 1, proof),
        (b"policy.elf", 5, image),
    )


def build(slot, model, arch):
    check(slot in SLOTS and model in PREFERENCE and arch in ISA)
    image, text = verified_build(model, arch)
    archive = Archive(encode(files(slot, model, arch, image, text, astral_receipt.issue())))
    load(archive).verify_files(archive)
    return archive


def reproduce(tree, item, arch, ceiling, checkpoint=lambda: None):
    """Bind all files and modes to the chosen recipe, including the proof inputs."""
    check(item.kind == "graft" and item.model in PREFERENCE and item.slot in SLOTS)
    check(item.arch == arch and item.entry == b"policy.elf" and item.root == tree.index.root)
    check(item.identity.cbom == BITS[item.slot] and not item.edges and not item.stubs)
    check(len(tree.index.entries) == 6)
    proof = tree.read(b"projection.vrwc", limit=astral_receipt.MAX_CERT)
    astral_receipt.replay(proof, item.identity.cbom, ceiling)
    image = tree.read(item.entry, limit=1 << 20)
    expected = files(item.slot, item.model, arch, image, item.text, astral_receipt.issue())
    for name, mode, contents in expected:
        checkpoint()
        row = tree.index.entries.get(name)
        check(row and row.size == len(contents) and row.mode == mode)
        check(tree.read(name, checkpoint=checkpoint) == contents, "graft derivation changed")
    checkpoint()
    check_image(item.model, arch, image, item.text)
    return Policy(item.root, item.model, item.slot, arch, item.text, image)

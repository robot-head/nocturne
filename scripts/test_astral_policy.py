"""A complete VPKG has to reproduce, even when the publisher is trusted."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from astral_manifest import ALL_CAPS, BITS, SLOTS, load
from astral_policy import build, files, reproduce
from astral_receipt import engine
from castore import Archive, encode
from castore_hash import digest
from policy_model import PREFERENCE
from prism_vault import Vault
from test_identity import invoke
from vpkg import Publisher, Trust, Vpkg


class Policies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A first native build of Sundance can outlive the CLI timeout.
        engine()

    def test_recipes(self):
        roots = set()
        for i, slot in enumerate(sorted(SLOTS)):
            model = tuple(PREFERENCE)[i % 2]
            arch = ("rv64", "aarch64", "x86_64")[i % 3]
            with self.subTest(slot=slot):
                archive = build(slot, model, arch)
                item = load(archive)
                policy = reproduce(archive, item, arch, BITS[slot])
                self.assertEqual(policy.preference, i % 2)
                self.assertEqual((policy.arch, policy.model, policy.slot), (arch, model, slot))
                self.assertEqual(item.identity.cbom, BITS[slot])
                self.assertNotIn(policy.root, roots)
                roots.add(policy.root)
                with self.assertRaises(PermissionError):
                    reproduce(archive, item, arch, 0)
                with self.assertRaises(ValueError):
                    reproduce(archive, item, "wrong", ALL_CAPS)

    def test_rebuild(self):
        archive = build("SchedPolicy", "policy-baseline-v1", "rv64")
        item = load(archive)
        original = reproduce(archive, item, "rv64", ALL_CAPS)
        proof = archive.read("projection.vrwc")

        def reject(entries):
            new = Archive(encode(entries))
            with self.assertRaises((PermissionError, ValueError)):
                reproduce(new, load(new), "rv64", ALL_CAPS)

        for name in (b"policy.ves", b"Policy.lean", b"projection.vrwc", b"Loom.toml"):
            reject([(k, row.mode, archive.read(k)+(b" " if k == name else b""))
                    for k, row in archive.index.entries.items()])
        args = (original.slot, original.model, original.arch)
        recipe = files(*args, original.image, original.text, proof)
        reject([*recipe, (b"extra", 1, b"another file")])
        reject([(k, 1 if k == b"policy.elf" else mode, data) for k, mode, data in recipe])
        ranked = build(original.slot, "policy-ranked-v1", "rv64")
        other = ranked.read("policy.elf")
        reject(files(*args, other, digest(other[128:]), proof))
        reject(files(*args, original.image, bytes(32), proof))

    def test_command(self):
        with TemporaryDirectory() as root:
            path = Path(root)
            with Vault(path) as vault:
                vault.run("create", "owner")
                trust = Trust([Publisher(vault.run("public", "owner"), BITS["CacheEvict"])])
            cmd = ("astral", "policy", "--vault", path, "--key=owner", "--slot=CacheEvict",
                   "--preference=ranked")
            raw = invoke(*cmd)
            pkg = Vpkg(raw, trust)
            item = load(pkg.tree)
            self.assertEqual(item.slot, "CacheEvict")
            self.assertEqual(item.model, "policy-ranked-v1")
            reproduce(pkg.tree, item, "rv64", BITS[item.slot])
            self.assertEqual(pkg.header.root, Vpkg(invoke(*cmd, "--stamp=9"), trust).header.root)
            self.assertEqual(invoke(*cmd, "--arch=other", status=2), b"")


if __name__ == "__main__":
    unittest.main(verbosity=2)

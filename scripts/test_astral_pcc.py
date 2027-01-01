"""Switch a signed graft through the full local toolchain, with no cached verdicts."""
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from astral_manifest import BITS
from astral_pager import Pager, PolicyPager
from astral_policy import build
from astral_store import Publisher, Store, initialize
from castore import Archive, PAGE, encode
from graft_service import Tenant
from prism_vault import Vault
from vpkg import write


class Activation(unittest.TestCase):
    slot = "FaultPolicy"

    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.vault = self.enterContext(Vault(self.base))
        self.vault.run("create", "local")
        pub = Publisher(self.vault.run("public", "local"), BITS[self.slot])
        self.path = self.base/"deployment"
        initialize(self.path, [pub], policy=pub.ceiling)
        self.archive = build(self.slot, "policy-ranked-v1", "rv64")

    def packet(self, data):
        stream = BytesIO()
        write(stream, data, self.vault, "local", 0)
        return stream.getvalue()

    def test_denied(self):
        archive = self.archive
        extra = [(name, row.mode, archive.read(name)) for name, row in archive.index.entries.items()]
        with Store(self.path) as store:
            store.stage(self.packet(archive))
            self.assertIsNone(store.policy_for(self.slot))
            with self.assertRaises(FileNotFoundError):
                PolicyPager(store, self.slot)
            for slot in ("CacheEvict", "system"):
                with self.assertRaises(ValueError):
                    store.activate(1, slot=slot)
            for name in (b"policy.elf", b"Policy.lean", b"policy.ves", b"projection.vrwc"):
                damaged = [(k, mode, v[:-1]+bytes([v[-1]^1]) if k == name else v)
                           for k, mode, v in extra]
                item, _ = store.stage(self.packet(Archive(encode(damaged))))
                with self.assertRaises((PermissionError, ValueError)):
                    store.activate(item.number, slot=self.slot)
            with patch.dict(os.environ, VESPER_AUDIT="/no-trusted-auditor"):
                with self.assertRaises(FileNotFoundError):
                    store.activate(1, slot=self.slot)
            self.assertEqual(store.profiles[self.slot].epoch, 0)
            self.assertIsNone(store.policy_for(self.slot))
            # Reading the contents as data confers no execute right.
            with Pager(store, 1) as space:
                self.assertEqual(space.fault(0).rights, 1)

    def test_checked(self):
        with Store(self.path) as store:
            tenant = Tenant(store)
            receipt = tenant.install(self.slot, self.packet(self.archive))
            pkg = store.package(1)
            self.assertEqual(tenant.live(), {self.slot: 1})
            self.assertEqual(tenant.choose(self.slot, 3, 0, 1).index, 1)
            exhausted = tenant.choose_live(self.slot, 3, 0, 1, fuel=0)
            self.assertTrue(exhausted.fallback)
            self.assertEqual(exhausted.index, 0)
            self.assertEqual(receipt["current"], pkg.number)
            self.assertEqual(receipt["root"], pkg.manifest.root.hex())
            audit = receipt["proof"]
            self.assertEqual(audit["external"]["controls"], 42)
            self.assertEqual(audit["solver_closure"]["controls"], 42)
            self.assertEqual(len(audit["external"]["declarations"]), 3)
            model, = audit["contracts"].values()
            self.assertEqual(len(model["theorems"]), 9)
            self.assertEqual(len(audit["solver"]["theorems"]), 8)
            active = store.policy_for(self.slot)
            self.assertEqual(active.root, pkg.manifest.root)
            with PolicyPager(store, self.slot) as space:
                self.assertEqual(space.resident, 0)
                self.assertEqual(space.read(0, len(active.image)), active.image)
                self.assertEqual(space.entry, 0x400080)
                for i in range((len(active.image)+PAGE-1)//PAGE):
                    self.assertEqual(space.fault(i).rights, 5)
            with patch.dict(os.environ, VESPER_LOGOS42="/no-external-checker"):
                other, _ = store.stage(self.packet(build(self.slot, "policy-baseline-v1", "rv64")))
                with self.assertRaises(PermissionError):
                    store.activate(other.number, slot=self.slot)
                self.assertEqual(store.policy_for(self.slot), active)
        with Store(self.path) as store:
            self.assertEqual(store.profiles[self.slot].epoch, 1)
            self.assertFalse(Tenant(store).live())
            with self.assertRaises(PermissionError):
                PolicyPager(store, self.slot)


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Sign, reproduce and start the exact UEFI generation with a disposable NVMe disk."""
from dataclasses import replace
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from astral_machine import Plan, active, verify_inputs
from astral_store import Publisher, Store, initialize
from console_boot import selected
import efi_slots
from guest_service import reduction
import oxbow
from prism_vault import Vault
from rv64 import ROOT


class Firmware(unittest.TestCase):
    plan = Plan("x86_64", 1, 2, firmware=True)

    def test_targets(self):
        self.assertEqual(self.plan.mask, replace(self.plan, firmware=False).mask)
        for change in (dict(arch="rv64"), dict(arch="aarch64"), dict(harts=2),
                       dict(display=True), dict(origin="https://example.org"), dict(firmware=1)):
            with self.assertRaises(ValueError):
                replace(self.plan, **change).encode()

    def test_generation(self):
        base = Path(self.enterContext(TemporaryDirectory()))
        keys, path, disk = base/"keys", base/"store", base/"data"
        keys.mkdir(mode=0o700)
        with Vault(keys) as vault:
            vault.run("create", "builder")
            public = vault.run("public", "builder")
        plan = self.plan
        initialize(path, [Publisher(public, plan.mask)], policy=plan.mask, arch=plan.arch)
        oxbow.format_volume(disk, blocks=64)
        signer = [ROOT/"bin/astral", "machine", "--arch", "x86_64",
                  "--from-source", "--uefi", "--access", "write",
                  "--vault", keys, "--key", "builder"]
        signed = subprocess.check_output(signer)
        trial = efi_slots.Trial(disk, True)
        with Store(path) as store:
            item, _ = store.stage(signed)
            issued, images = verify_inputs(item, store.arch, plan.mask)
            self.assertEqual(plan, issued)
            self.assertTrue(images.efi.startswith(b"MZ"))
            self.assertEqual(item.tree.read(b"boot.json"), (ROOT/"nucleus/abi/boot.json").read_bytes())
            with self.assertRaises(ValueError):
                store.activate(item.number, uefi=trial)
            receipt = store.activate(item.number)["proof"]["machine"]
            self.assertTrue(receipt["uefi"])
            self.assertEqual(receipt["root"], item.manifest.root.hex())
            self.assertIn("Machine.firmwareTarget", receipt["theorems"])
            self.assertIn("Machine.firmwareChange", receipt["theorems"])
            for other in (replace(plan, firmware=False), replace(plan, access=0), replace(plan, access=1)):
                with self.assertRaises(ValueError):
                    active(store, other)
            log = selected(store, plan.arch, 1, b'oxbow put note "evening sky"\n',
                           volume=disk, writable=True, firmware=True)
            self.assertIn(b"UEFI  extents=", log)
            self.assertIn(b"MSI-X  admin=224  io=225", log)
            self.assertIn(b"committed generation=2", log)
            old = store._admissions["system"][1]
            service = ROOT/"examples/vesh/slow.vesh"
            candidate, _ = store.stage(subprocess.check_output([*signer, "--service", service]))
            for change in (dict(uefi=trial, preview=True), dict(uefi=efi_slots.Trial()),
                           dict(uefi=efi_slots.Trial(disk)), dict(uefi=efi_slots.Trial(None, True))):
                with self.assertRaises(ValueError):
                    store.activate(candidate.number, **change)
            self.assertEqual(store.profiles["system"].current, item.number)
            switched = store.activate(candidate.number, uefi=trial)
            self.assertEqual(switched["uefi"], dict(boot_next=2, fallback=1,
                             fallback_root=item.manifest.root.hex(), console="retired"))
            self.assertEqual(switched["previous"], 1)
            self.assertEqual(switched["current"], 2)
            current = store.profiles["system"]
            with self.assertRaises(ValueError):
                store.activate(candidate.number, uefi=trial)
            pipe = reduction(service.read_bytes())
            commands = b'frame put "0,3,50,200,9,0"\nprism service\n'
            log = selected(store, plan.arch, 1, commands, volume=disk, writable=True,
                           service=pipe, firmware=True)
            self.assertIn(b'{"count":1,"sum":50}', log)

            # Simulate damage after both signed images passed admission. Reuse
            # this test's two live proofs to isolate just the failure path.
            proofs = [old, store._admissions["system"][1]]
            assemble = efi_slots.disk

            def damaged(work, stable, target):
                return assemble(work, stable, replace(target, board=bytes(len(target.board))))

            with patch("astral_pcc.admit", side_effect=proofs), patch("efi_slots.disk", damaged):
                with self.assertRaisesRegex(efi_slots.Fallback, "recovered generation 2"):
                    store.activate(item.number, uefi=trial)
            self.assertEqual(store.profiles["system"], current)
        with Store(path) as store:
            self.assertEqual(store.profiles["system"], current)
        with oxbow.Volume(disk) as fs:
            self.assertEqual(fs.read("note"), b"evening sky")


if __name__ == "__main__":
    unittest.main(verbosity=2)

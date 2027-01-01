"""Exercise signed serial generations against the released board images."""
from io import BytesIO
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from astral_cli import subdirectory
from astral_machine import Images, Plan, active, build, read_plan, verify_inputs
from astral_manifest import BITS
from astral_store import Publisher, Store, initialize
from console_boot import selected
from oxbow import Volume
from prism_vault import Vault
from test_astral_manifest import tree
from vpkg import write


IMAGES = None
if __name__ == "__main__" and len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
    IMAGES = Path(sys.argv.pop(1))


@unittest.skipUnless(IMAGES, "supply a tested console export")
class System(unittest.TestCase):
    plan = Plan("rv64", 1, 2)

    @classmethod
    def setUpClass(cls):
        cls.home = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.vault = cls.enterClassContext(Vault(cls.home))
        cls.vault.run("create", "builder")
        cls.public = cls.vault.run("public", "builder")
        with subdirectory(IMAGES/"riscv64") as src:
            cls.archive = build(src, cls.plan)
        cls.data = cls.sign(cls.archive)

    @classmethod
    def sign(cls, archive):
        out = BytesIO()
        write(out, archive, cls.vault, "builder", 0)
        return out.getvalue()

    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))

    def test_ceilings(self):
        original = self.plan.mask
        for i, bit in enumerate(["FsWrite", "SystemBoot", "Ffi[Worker]"]):
            reduced = original ^ BITS[bit]
            for j, (owner, publisher) in enumerate(((original, reduced), (reduced, original))):
                path = self.path/f"store-{i}-{j}"
                initialize(path, [Publisher(self.public, publisher)], policy=owner)
                with Store(path) as store:
                    with self.assertRaises(ValueError):
                        store.stage(self.data)
                    self.assertEqual(store.status()["packages"], 0)

    def test_reproduction_required(self):
        directory = self.path/"ledger"
        initialize(directory, [Publisher(self.public, self.plan.mask)], policy=self.plan.mask)
        with Store(directory) as store:
            item, _ = store.stage(self.data)
            self.assertEqual(read_plan(item, "rv64"), self.plan)
            self.assertRaises(ValueError, read_plan, item, "aarch64")
            self.assertRaises(ValueError, store.activate, 1, slot="FaultPolicy")
            # Even an otherwise valid machine with the same user tasks and
            # different board-grant code must fail reproduction.
            mismatch = Images((IMAGES/"riscv64/volume-ro.elf").read_bytes(),
                              self.archive.read(b"user.elf"), self.archive.read(b"worker.elf"))
            with patch("astral_machine._rebuild", return_value=mismatch):
                with self.assertRaisesRegex(ValueError, "differs"):
                    store.activate(1)
            self.assertEqual(store.profiles["system"].epoch, 0)
            self.assertNotIn("system", store._admissions)

    def test_sources(self):
        for target in ("aarch64", "x86_64"):
            with self.subTest(target=target):
                plan = Plan(target, 1, 0)
                with subdirectory(IMAGES/target) as src:
                    package = self.sign(build(src, plan))
                    self.assertRaises(ValueError, build, src, Plan(target, 1, 2))
                path = self.path/target
                initialize(path, [Publisher(self.public, plan.mask)], policy=plan.mask, arch=target)
                with Store(path) as store:
                    item, _ = store.stage(package)
                    verified, images = verify_inputs(item, target, plan.mask)
                    self.assertEqual(plan, verified)
                    self.assertEqual(images.text_id(plan), item.manifest.text)
                    self.assertEqual(bool(images.flat), target == "x86_64")
        root = self.path/"source"
        root.mkdir()
        (root/"volume-rw.elf").symlink_to((IMAGES/"riscv64"/"volume-rw.elf").resolve())
        with subdirectory(root) as directory:
            self.assertRaises(OSError, build, directory, self.plan)

    def test_switch_and_boot(self):
        path = self.path/"ledger"
        initialize(path, [Publisher(self.public, self.plan.mask)], policy=self.plan.mask)
        disk = self.path/"writable.oxbow"
        shutil.copyfile(IMAGES/"riscv64/evening.oxbow", disk)
        with Store(path) as store:
            package, _ = store.stage(self.data)
            result = store.activate(package.number)
            proof = result["proof"]["machine"]
            self.assertEqual(proof["root"], package.manifest.root.hex())
            self.assertEqual(proof["text"], package.manifest.text.hex())
            self.assertEqual((len(proof["theorems"]), proof["controls"]), (14, 42))
            self.assertRaises(ValueError, active, store, Plan("rv64", 1, 1))
            self.assertRaises(ValueError, active, store, Plan("rv64", 2, 2))
            self.assertRaises(ValueError, selected, store, "aarch64", 1, b"")
            out = selected(store, "riscv64", 1, b"oxbow load greeting\nprism vscan e\noxbow save clone",
                           volume=disk, writable=True)
            self.assertIn(b"matches=2 0 2\n", out)
            self.assertIn(b"committed generation=", out)
            with Volume(disk, background=False) as mounted:
                self.assertEqual(mounted.read("clone"), b"evening star")
        # The persisted head confers no live execution decision. A failed
        # local reproduction cannot silently fall back to unsigned boot.
        with Store(path) as store:
            with patch("astral_machine._rebuild", side_effect=PermissionError("unavailable")):
                self.assertRaises(PermissionError, active, store, self.plan)
                second, _ = store.stage(self.sign(tree("unrelated")))
                store.activate(second.number)
                self.assertRaises(ValueError, active, store, self.plan)
                self.assertRaises(PermissionError, store.activate)
                self.assertEqual(store.profiles["system"].current, second.number)


if __name__ == "__main__":
    unittest.main(verbosity=2)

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
        for i, bit in enumerate(["Dma", "FsRead", "FsWrite", "SystemBoot", "Ffi[Worker]"]):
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
            for access, board in enumerate(("board", "volume-ro", "volume-rw")):
                with self.subTest(target=target, access=access):
                    plan = Plan(target, 1, access)
                    folder = IMAGES/target
                    with subdirectory(folder) as src:
                        package = self.sign(build(src, plan))
                        self.assertRaises(ValueError, build, src, Plan(target, 2, access))
                    path = self.path/f"{target}-{access}"
                    initialize(path, [Publisher(self.public, plan.mask)], policy=plan.mask, arch=target)
                    with Store(path) as store:
                        item, _ = store.stage(package)
                        verified, images = verify_inputs(item, target, plan.mask)
                        self.assertEqual(plan, verified)
                        self.assertEqual(images.text_id(plan), item.manifest.text)
                        self.assertEqual(images.board, (folder/(board+".elf")).read_bytes())
                        data = (folder/(board+".bin")).read_bytes() if target == "x86_64" else b""
                        self.assertEqual(images.flat, data)
        # A PC flat image from a different grant must not be signed.
        other = self.path/"mixed"
        other.mkdir()
        for name in ("volume-ro.elf", "user.elf", "worker.elf"):
            shutil.copyfile(IMAGES/"x86_64"/name, other/name)
        shutil.copyfile(IMAGES/"x86_64"/"volume-rw.bin", other/"volume-ro.bin")
        with subdirectory(other) as src:
            self.assertRaises(ValueError, build, src, Plan("x86_64", 1, 1))
        root = self.path/"source"
        root.mkdir()
        (root/"volume-rw.elf").symlink_to((IMAGES/"riscv64"/"volume-rw.elf").resolve())
        with subdirectory(root) as directory:
            self.assertRaises(OSError, build, directory, self.plan)

    def test_switch_and_boot(self):
        for plan in (self.plan, Plan("aarch64", 1, 1), Plan("x86_64", 1, 2)):
            with self.subTest(arch=plan.arch):
                with subdirectory(IMAGES/plan.target) as src:
                    data = self.sign(build(src, plan))
                self.check_boot(plan, data)

    def check_boot(self, plan, data):
        path = self.path/plan.arch
        initialize(path, [Publisher(self.public, plan.mask)], policy=plan.mask, arch=plan.arch)
        disk = self.path/f"{plan.arch}.oxbow"
        sample = IMAGES/plan.target/"evening.oxbow"
        shutil.copyfile(sample, disk)
        with Store(path) as store:
            package, _ = store.stage(data)
            result = store.activate(package.number)
            proof = result["proof"]["machine"]
            self.assertEqual(proof["root"], package.manifest.root.hex())
            self.assertEqual(proof["text"], package.manifest.text.hex())
            self.assertEqual((len(proof["theorems"]), proof["controls"]), (16, 42))
            self.assertRaises(ValueError, active, store, Plan(plan.arch, 1, 3-plan.access))
            self.assertRaises(ValueError, active, store, Plan(plan.arch, 2, plan.access))
            other = "aarch64" if plan.arch == "rv64" else "riscv64"
            self.assertRaises(ValueError, selected, store, other, 1, b"")
            self.assertRaises(ValueError, selected, store, plan.target, 1, b"", volume=disk,
                              writable=plan.access != 2)
            out = selected(store, plan.target, 1, b"oxbow load greeting\nprism vscan e\noxbow save clone",
                           volume=disk, writable=plan.access == 2)
            self.assertIn(b"matches=2 0 2\n", out)
            if plan.access == 2:
                self.assertIn(b"committed generation=", out)
                with Volume(disk, background=False) as mounted:
                    self.assertEqual(mounted.read("clone"), b"evening star")
            else:
                self.assertIn(b"volume read only\n", out)
                self.assertEqual(disk.read_bytes(), sample.read_bytes())
        # The persisted head confers no live execution decision. A failed
        # local reproduction cannot silently fall back to unsigned boot.
        with Store(path) as store:
            with patch("astral_machine._rebuild", side_effect=PermissionError("unavailable")):
                self.assertRaises(PermissionError, active, store, plan)
                second, _ = store.stage(self.sign(tree("unrelated")))
                store.activate(second.number)
                self.assertRaises(ValueError, active, store, plan)
                self.assertRaises(PermissionError, store.activate)
                self.assertEqual(store.profiles["system"].current, second.number)


if __name__ == "__main__":
    unittest.main(verbosity=2)

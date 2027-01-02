"""Exercise signed serial and display generations against the released board images."""
from dataclasses import replace
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from astral_cli import subdirectory
from astral_machine import Images, Plan, active, build, read_plan, verify_inputs
from astral_manifest import BITS, load
from castore import Archive, encode
from astral_store import Publisher, Store, initialize
from console_boot import selected
from oxbow import Volume
from prism_vault import Vault
from test_astral_manifest import tree
from vpkg import write


IMAGES = None
DISPLAY = False
KEYBOARD = False
if __name__ == "__main__" and "--display" in sys.argv:
    DISPLAY = True
    sys.argv.remove("--display")
if __name__ == "__main__" and "--keyboard" in sys.argv:
    KEYBOARD = True
    sys.argv.remove("--keyboard")
if __name__ == "__main__" and len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
    IMAGES = Path(sys.argv.pop(1))


@unittest.skipUnless(IMAGES, "supply a tested console export")
class System(unittest.TestCase):
    plan = Plan("rv64", 1, 2, DISPLAY, keyboard=KEYBOARD)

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
        requirements = ["Dma", "FsRead", "FsWrite", "SystemBoot", "Ffi[Worker]"]
        if DISPLAY:
            requirements.append("Display")
        if KEYBOARD:
            requirements.append("Input")
        for i, bit in enumerate(requirements):
            reduced = original ^ BITS[bit]
            for j, (owner, publisher) in enumerate(((original, reduced), (reduced, original))):
                path = self.path/f"store-{i}-{j}"
                initialize(path, [Publisher(self.public, publisher)], policy=owner)
                with Store(path) as store:
                    with self.assertRaises(ValueError):
                        store.stage(self.data)
                    self.assertEqual(store.status()["packages"], 0)

    def test_keyboard_shape(self):
        path = self.path/"profile"
        initialize(path, [Publisher(self.public, self.plan.mask)], policy=self.plan.mask)
        with Store(path) as store:
            item, _ = store.stage(self.data)
            self.assertEqual(b"keyboard.json" in self.archive.index.entries, KEYBOARD)
            raw = self.plan.encode()
            for flag in (raw[11] ^ 8, raw[11] | 16):
                parts = [(name, row.mode, self.archive.read(name)) for name, row in
                         self.archive.index.entries.items() if name != b"machine.v1"]
                parts.append((b"machine.v1", 1, raw[:11]+bytes([flag])+raw[12:]))
                tree = Archive(encode(parts))
                candidate = replace(item, manifest=load(tree), tree=tree)
                self.assertRaises(ValueError, read_plan, candidate, "rv64")
            if KEYBOARD:
                parts = [(name, row.mode, self.archive.read(name)) for name, row in
                         self.archive.index.entries.items() if name != b"keyboard.json"]
                tree = Archive(encode([*parts, (b"keyboard.json", 1, b"{}")]))
                candidate = replace(item, manifest=load(tree), tree=tree)
                self.assertRaises(ValueError, verify_inputs, candidate, "rv64", self.plan.mask)

    def test_origin_shape(self):
        # Re-index each malformed candidate so the root and manifest agree.
        # All failures must occur while parsing the plan, before any build.
        directory = self.path/"ledger"
        elevated = self.plan.mask | BITS["Dma"] | BITS["NetBroker"]
        initialize(directory, [Publisher(self.public, elevated)], policy=elevated)
        with Store(directory) as store:
            item, _ = store.stage(self.data)
            recipe = self.plan.encode()
            inputs = [(key, row.mode, self.archive.read(key)) for key, row in
                      self.archive.index.entries.items() if key != b"machine.v1"]
            site = b"https://nocturne.invalid"
            for flag, origin in ((0, site), (1, site), (2, None), (3, None), (4, None), (255, site),
                                 (2, b""), (2, b"\xff"), (2, b"x"*257), (2, site+b"/path"),
                                 (2, site), (3, site)):
                with self.subTest(flag=flag, origin=origin):
                    updated = recipe[:11]+bytes([flag | (8 if KEYBOARD else 0)])+recipe[12:]
                    extras = [] if origin is None else [(b"origin.v1", 1, origin)]
                    tree = Archive(encode([*inputs, (b"machine.v1", 1, updated), *extras]))
                    candidate = replace(item, tree=tree, manifest=load(tree))
                    self.assertRaises((ValueError, PermissionError), read_plan, candidate, "rv64")
            with subdirectory(IMAGES/"riscv64") as src:
                self.assertRaisesRegex(ValueError, "source build", build, src,
                                       replace(self.plan, origin=site.decode()))

    def test_service_shape(self):
        from guest_service import reduction
        from service_note import encode as describe, MAX_SIZE
        note = describe(reduction("vscan --metrics |>> vrel --count"))
        plan = replace(self.plan, service=note)
        with subdirectory(IMAGES/"riscv64") as src:
            self.assertRaisesRegex(ValueError, "source build", build, src, plan)
        directory = self.path/"ledger"
        initialize(directory, [Publisher(self.public, plan.mask)], policy=plan.mask)
        with Store(directory) as store:
            original, _ = store.stage(self.data)
            inputs = [(key, row.mode, self.archive.read(key)) for key, row in
                      self.archive.index.entries.items() if key != b"machine.v1"]

            def candidate(feature, value):
                extra = [] if value is None else [(b"service.v1", 1, value)]
                machine = plan.encode() if feature else self.plan.encode()
                tree = Archive(encode([*inputs, (b"machine.v1", 1, machine), *extra]))
                return replace(original, tree=tree, manifest=load(tree))

            for feature, value in ((False, note), (True, None), (True, b""), (True, note[:-1]),
                                   (True, note+b"x"), (True, bytes(MAX_SIZE+1))):
                with self.subTest(feature=feature, length=len(value or b"")):
                    item = candidate(feature, value)
                    self.assertRaises((ValueError, PermissionError), read_plan, item, "rv64")
            valid = candidate(True, note)
            self.assertEqual(read_plan(valid, "rv64"), plan)
            # The matching, locally pinned reduction model is still missing.
            self.assertRaises(ValueError, verify_inputs, valid, "rv64", plan.mask)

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
                    plan = replace(self.plan, arch=target, access=access)
                    folder = IMAGES/target
                    with subdirectory(folder) as src:
                        package = self.sign(build(src, plan))
                        self.assertRaises(ValueError, build, src, replace(plan, harts=2))
                        with self.assertRaisesRegex(ValueError, "client display"):
                            build(src, Plan(target, 1, access, not DISPLAY))
                    path = self.path/f"{target}-{access}"
                    initialize(path, [Publisher(self.public, plan.mask)], policy=plan.mask, arch=target)
                    with Store(path) as store:
                        item, _ = store.stage(package)
                        verified, images = verify_inputs(item, target, plan.mask)
                        self.assertEqual(plan, verified)
                        for name in (b"screen.json", b"monitor.json", b"FONT.txt"):
                            self.assertEqual(name in item.tree.index.entries, DISPLAY)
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
            self.assertRaises(ValueError, build, src, replace(self.plan, arch="x86_64", access=1))
        root = self.path/"source"
        root.mkdir()
        (root/"volume-rw.elf").symlink_to((IMAGES/"riscv64"/"volume-rw.elf").resolve())
        with subdirectory(root) as directory:
            self.assertRaises(OSError, build, directory, self.plan)

    def test_prism_switch(self):
        # Success is a single JSON document, including on a cold driver build.
        plan = replace(self.plan, arch="x86_64", access=1)
        path = self.path/"prism"
        initialize(path, [Publisher(self.public, plan.mask)], policy=plan.mask, arch=plan.arch)
        with subdirectory(IMAGES/plan.target) as src:
            data = self.sign(build(src, plan))
        with Store(path) as store:
            package, _ = store.stage(data)
        tool = Path(__file__).resolve().parents[1]/"bin/prism"
        output = subprocess.check_output([tool, "--store", path, "astral", "switch", str(package.number)])
        result = json.loads(output)
        self.assertEqual(result["current"], package.number)
        self.assertEqual(result["root"], package.manifest.root.hex())
        self.assertIs(result["proof"]["machine"]["display"], DISPLAY)
        self.assertIs(result["proof"]["machine"]["keyboard"], KEYBOARD)

    def test_switch_and_boot(self):
        for plan in (self.plan, replace(self.plan, arch="aarch64", access=1),
                     replace(self.plan, arch="x86_64")):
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
            self.assertEqual((len(proof["theorems"]), proof["controls"]), (31, 42))
            self.assertIs(proof["display"], DISPLAY)
            self.assertIs(proof["keyboard"], KEYBOARD)
            self.assertRaises(ValueError, active, store, replace(plan, access=3-plan.access))
            self.assertRaises(ValueError, active, store, replace(plan, harts=2))
            other = "aarch64" if plan.arch == "rv64" else "riscv64"
            self.assertRaises(ValueError, selected, store, other, 1, b"")
            self.assertRaises(ValueError, selected, store, plan.target, 1, b"", volume=disk,
                              writable=plan.access != 2, display=DISPLAY, keyboard=KEYBOARD)
            self.assertRaises(ValueError, selected, store, plan.target, 1, b"", volume=disk,
                              writable=plan.access == 2, display=not DISPLAY, keyboard=KEYBOARD)
            self.assertRaises(ValueError, selected, store, plan.target, 1, b"", volume=disk,
                              writable=plan.access == 2, display=DISPLAY, keyboard=not KEYBOARD)
            capture = self.path/(plan.arch+".png") if DISPLAY else None
            out = selected(store, plan.target, 1, b"oxbow load greeting\nprism vscan e\noxbow save clone",
                           volume=disk, writable=plan.access == 2, capture=capture, keyboard=KEYBOARD)
            self.assertEqual(b"display:rw" in out, DISPLAY)
            if DISPLAY:
                self.assertEqual(capture.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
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

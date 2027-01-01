"""Check closed ZIP membership and the standalone RV64 volume launcher."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from console_bundle import pack

ARTIFACT = None
if __name__ == "__main__" and len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
    ARTIFACT = Path(sys.argv.pop(1))


class Packaging(unittest.TestCase):
    def test_closed_set(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        (root/"unrelated").write_text("not exported")
        launcher = root/"boot.sh"
        launcher.write_bytes(b"head")
        manifest = root/"SHA256SUMS"
        manifest.write_text(sha256(b"head").hexdigest()+"  boot.sh\n")
        images = {"x86_64": [launcher, manifest]}
        path = root/"out.zip"
        self.assertEqual(pack(path, images), sha256(path.read_bytes()).hexdigest())
        original = path.read_bytes()
        with ZipFile(path) as archive:
            self.assertEqual(archive.namelist(), ["nocturne/README.txt", "nocturne/x86_64/boot.sh",
                                                  "nocturne/x86_64/SHA256SUMS"])
            self.assertEqual(archive.read("nocturne/x86_64/boot.sh"), b"head")
            self.assertNotIn(b"volume.py", archive.read("nocturne/README.txt"))
        launcher.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            pack(path, images)
        self.assertEqual(path.read_bytes(), original)
        with self.assertRaises(ValueError):
            pack(root/"boot.sh", images)

    @unittest.skipUnless(ARTIFACT, "supply the console test ZIP to run QEMU")
    def test_launch(self):
        from oxbow import Volume
        root = Path(self.enterContext(TemporaryDirectory()))
        with ZipFile(ARTIFACT) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(len(set(archive.namelist())), len(archive.namelist()))
            for name in archive.namelist():
                self.assertTrue(name.startswith("nocturne/") and ".." not in Path(name).parts)
            archive.extractall(root)
        for name in ("riscv64", "aarch64", "x86_64"):
            folder = root/"nocturne"/name
            result = subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=folder, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((folder/"volume.py").exists(), name == "riscv64")
        folder = root/"nocturne"/"riscv64"
        sample = folder/"evening.oxbow"
        image = root/"copy,0.oxbow"
        shutil.copyfile(sample, image)
        launch = [sys.executable, "-I", folder/"volume.py", image]
        result = subprocess.run(launch, cwd=root, timeout=120, capture_output=True,
                                input=b"oxbow load greeting\nprism vscan e\noxbow save note\nexit\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"matches=2 0 2\n", result.stdout)
        self.assertIn(b"volume read only\n", result.stdout)
        self.assertEqual(sample.read_bytes(), image.read_bytes())
        result = subprocess.run([*launch, "--write-volume"], cwd=root, timeout=120,
                                input=b"oxbow put note dusk\nexit\n", capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"committed generation=", result.stdout)
        with Volume(image, background=False) as fs:
            self.assertEqual(fs.read("note"), b"dusk")
        # Replacing the read-only board with its writable counterpart
        # must be detected before opening the volume or invoking QEMU.
        shutil.copyfile(folder/"volume-rw.elf", folder/"volume-ro.elf")
        result = subprocess.run(launch, cwd=root, timeout=10, capture_output=True, input=b"exit\n")
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"changed board image", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)

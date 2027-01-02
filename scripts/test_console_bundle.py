"""Check closed ZIP membership and the standalone volume launchers."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from console_bundle import pack

ARTIFACT = None
if __name__ == "__main__" and len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
    ARTIFACT = Path(sys.argv.pop(1))


class Packaging(unittest.TestCase):
    def test_compiler_host(self):
        from console_bundle import compiler_info
        from vesper_release import resolve
        for system, machine, name in (("Linux", "x86_64", "Linux x86-64"),
                                      ("Darwin", "arm64", "macOS arm64")):
            with self.subTest(system=system), patch("platform.system", return_value=system), \
                    patch("platform.machine", return_value=machine):
                spec = resolve(True)
                path = Path(f"{spec.folder}-{spec.sha256}")/"vesper"
                with patch.dict(os.environ, NOCTURNE_VESPER_RELEASE=json.dumps(vars(spec)),
                                VESPER=str(path)):
                    self.assertIn(f"{name} compiler archive SHA-256  {spec.sha256}", compiler_info())

    def test_release_record(self):
        from vesper_release import resolve
        spec = resolve(True)
        root = Path(self.enterContext(TemporaryDirectory()))
        archive = root/"images.zip"
        manifest = root/"SHA256SUMS"
        manifest.write_bytes(b"")
        compiler = root/f"{spec.folder}-{spec.sha256}"/"vesper"
        with patch.dict(os.environ, NOCTURNE_VESPER_RELEASE=json.dumps(vars(spec)),
                        VESPER=str(compiler)):
            for text in (None, "UEFI\n"):
                pack(archive, {"x86_64": [manifest]}, readme=text)
                with ZipFile(archive) as bundle:
                    guide = bundle.read("nocturne/README.txt").decode()
                    self.assertIn(spec.revision, guide)
                    self.assertIn(spec.tag, guide)
                    self.assertIn(spec.sha256, guide)
            original = archive.read_bytes()
            os.environ["VESPER"] = str(root/"vesper")
            with self.assertRaises(ValueError):
                pack(archive, {"x86_64": [manifest]})
            self.assertEqual(archive.read_bytes(), original)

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
        root = Path(self.enterContext(TemporaryDirectory()))
        with ZipFile(ARTIFACT) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(len(set(archive.namelist())), len(archive.namelist()))
            for name in archive.namelist():
                self.assertTrue(name.startswith("nocturne/") and ".." not in Path(name).parts)
            guide = archive.read("nocturne/README.txt")
            if selected := os.environ.get("NOCTURNE_VESPER_RELEASE"):
                self.assertIn(json.loads(selected)["revision"].encode(), guide)
            keyboard = b"virtio-keyboard-" in archive.read("nocturne/riscv64/boot.sh")
            self.assertEqual(b"US keyboard" in guide, keyboard)
            self.assertEqual(b"F12 inspects" in guide, keyboard)
            display = "nocturne/aarch64/FONT.txt" in archive.namelist()
            self.assertEqual(b"aarch64/boot-16k.sh" in guide, not display)
            self.assertEqual("nocturne/aarch64/board-16k.elf" in archive.namelist(), not display)
            self.assertEqual(b"x86_64/boot-la57.sh" in guide, not display)
            for file in ("boot-la57.sh", "board-la57.bin", "board-la57.elf", "session-la57.txt"):
                self.assertEqual("nocturne/x86_64/"+file in archive.namelist(), not display)
            self.assertEqual(b"aarch64/boot-m1n1.sh" in guide, not display)
            self.assertEqual(b"Pass --sprr" in guide, not display)
            for file in ("boot-m1n1.sh", "m1n1-virt.bin", "m1n1-fixture.elf", "session-m1n1.txt",
                         "m1n1-virt-sprr.bin", "session-m1n1-sprr.txt"):
                self.assertEqual("nocturne/aarch64/"+file in archive.namelist(), not display)
            self.assertFalse(any("nocturne-m4" in file for file in archive.namelist()))
            archive.extractall(root)
        for arch in ("riscv64", "aarch64", "x86_64"):
            with self.subTest(arch=arch):
                self.assertIn(f"{arch}/volume.py {arch}/evening.oxbow".encode(), guide)
                for name in ("boot.sh", "volume.py"):
                    self.assertEqual(b"virtio-keyboard-" in (root/"nocturne"/arch/name).read_bytes(),
                                     keyboard)
                self.check_launch(root, root/"nocturne"/arch)

    def check_launch(self, root, folder):
        from oxbow import Volume
        result = subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=folder, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        env = {**os.environ, "NOCTURNE_HEADLESS": "1"}
        display = (folder/"FONT.txt").exists()
        if display:
            self.assertIn(b"Bitstream", (folder/"FONT.txt").read_bytes())
        commands = (b'prism sysinfo\nframe put "<h1>evening</h1>"\n'
                    b'vscan e |> vtop --by=@offset --limit=1\n'
                    b'prism vwire --offset=4 --width=1\n'
                    b'prism vpatch --offset=4 --width=1 --value=69\n'
                    b'folio\n star\x0flumen\nexit\n')
        word = b'{"offset":4,"width":1,"value":101}\n'
        result = subprocess.run(["sh", folder/"boot.sh"], cwd=root, capture_output=True,
                                timeout=120, env=env, input=commands)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"Selector: 129\n", result.stdout)
        self.assertIn(b"init@nocturne-virt\n", result.stdout)
        self.assertIn(b"Nucleus:  Vesper  4 KiB pages\n", result.stdout)
        profile = b"display" if display else b"serial"
        self.assertIn(b"Nocturne 0.1.0 ["+profile+b"]\n", result.stdout)
        self.assertIn(b"Shell:    vesh  "+profile+b" profile\n", result.stdout)
        self.assertIn(word, result.stdout)
        self.assertIn(b"matches=1 6\n", result.stdout)
        self.assertIn(b"Folio  applied 21 bytes\n", result.stdout)
        self.assertIn(b"Lumen  frame  page=1/1\n| # Evening\n| star\n", result.stdout)
        self.assertEqual(b"display:rw]" in result.stdout, display)
        self.assertTrue(result.stdout.endswith(b"Nucleus  donation retired\n"))
        if folder.name == "x86_64" and not display:
            other = subprocess.run(["sh", folder/"boot-la57.sh"], cwd=root, capture_output=True,
                                   timeout=120, env=env, input=commands)
            self.assertEqual(other.returncode, 0, other.stderr)
            self.assertIn(b"ISA:      x86_64  PML4  CPL3\n", result.stdout)
            self.assertIn(b"Nocturne  x86-64  IDT  PML5\n", other.stdout)
            self.assertIn(b"ISA:      x86_64  PML5  CPL3\n", other.stdout)
            self.assertIn(b"Nucleus:  Vesper  4 KiB pages\n", other.stdout)
            self.assertIn(b"matches=1 6\n", other.stdout)
            self.assertIn(word, other.stdout)
            self.assertIn(b"Lumen  frame  page=1/1\n| # Evening\n| star\n", other.stdout)
            self.assertTrue(other.stdout.endswith(b"Nucleus  donation retired\n"))
        if folder.name == "aarch64" and not display:
            other = subprocess.run(["sh", folder/"boot-16k.sh"], cwd=root, capture_output=True,
                                   timeout=120, env=env, input=commands)
            self.assertEqual(other.returncode, 0, other.stderr)
            self.assertNotIn(b"TG0=16KiB", result.stdout)
            self.assertIn(b"TG0=16KiB", other.stdout)
            self.assertIn(b"Nucleus:  Vesper  16 KiB pages\n", other.stdout)
            self.assertIn(b"Selector: 129\n", other.stdout)
            self.assertIn(word, other.stdout)
            self.assertIn(b"Lumen  frame  page=1/1\n| # Evening\n| star\n", other.stdout)
            self.assertTrue(other.stdout.endswith(b"Nucleus  donation retired\n"))
            for flags in ([], ["--sprr"]):
                relocated = subprocess.run(["sh", folder/"boot-m1n1.sh", *flags], cwd=root,
                                           capture_output=True, timeout=120, env=env, input=commands)
                self.assertEqual(relocated.returncode, 0, relocated.stderr)
                self.assertIn(b"AArch64 EL1  m1n1 fixture\nTranslation  TG0=16KiB", relocated.stdout)
                self.assertEqual(b"Isolation  SPRR fixture\n" in relocated.stdout, bool(flags))
                self.assertIn(b"Selector: 129\n", relocated.stdout)
                self.assertIn(word, relocated.stdout)
                self.assertIn(b"init@nocturne-m1n1\n", relocated.stdout)
                self.assertIn(b"Nucleus:  Vesper  16 KiB pages\n", relocated.stdout)
                self.assertIn(b"Lumen  frame  page=1/1\n| # Evening\n| star\n", relocated.stdout)
                self.assertTrue(relocated.stdout.endswith(b"Nucleus  donation retired\n"))
            bad = subprocess.run(["sh", folder/"boot-m1n1.sh", "--invalid"], cwd=root,
                                 capture_output=True, timeout=5, env=env, input=b"")
            self.assertEqual(bad.returncode, 2)
            self.assertIn(b"usage:", bad.stderr)
        sample = folder/"evening.oxbow"
        image = root/"copy,0.oxbow"
        shutil.copyfile(sample, image)
        launch = [sys.executable, "-I", folder/"volume.py", image]
        result = subprocess.run(launch, cwd=root, timeout=120, capture_output=True, env=env,
                                input=b"oxbow load greeting\nprism vscan e\noxbow save note\nexit\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"matches=2 0 2\n", result.stdout)
        self.assertEqual(b"display:rw | oxbow:r]" in result.stdout, display)
        self.assertIn(b"volume read only\n", result.stdout)
        self.assertTrue(result.stdout.endswith(b"Nucleus  donation retired\n"))
        self.assertEqual(sample.read_bytes(), image.read_bytes())
        result = subprocess.run([*launch, "--write-volume"], cwd=root, timeout=120, env=env,
                                input=b"oxbow put note dusk\nexit\n", capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"committed generation=", result.stdout)
        self.assertEqual(b"display:rw | oxbow:rw]" in result.stdout, display)
        with Volume(image, background=False) as fs:
            self.assertEqual(fs.read("note"), b"dusk")
        if folder.name == "x86_64":
            # An ordinary QEMU status 0 is not a successful debug exit.
            stub = root/"qemu-system-x86_64"
            stub.write_text("#!/bin/sh\nexit 0\n")
            stub.chmod(0o700)
            result = subprocess.run(launch, cwd=root, timeout=10, capture_output=True,
                                    env={**os.environ, "PATH": str(root)}, input=b"exit\n")
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"supervisor exit 0, expected 33", result.stderr)
        # Replacing the read-only board with its writable counterpart
        # must be detected before opening the volume or invoking QEMU.
        suffix = ".bin" if folder.name == "x86_64" else ".elf"
        shutil.copyfile(folder/("volume-rw"+suffix), folder/("volume-ro"+suffix))
        result = subprocess.run(launch, cwd=root, timeout=10, capture_output=True, input=b"exit\n")
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"changed board image", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)

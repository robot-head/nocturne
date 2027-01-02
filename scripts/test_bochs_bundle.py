"""Verify the downloaded reset ROM, both CPU profiles and the isolated launcher."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ARCHIVE = None
if __name__ == "__main__" and len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
    ARCHIVE = Path(sys.argv.pop(1))


@unittest.skipUnless(ARCHIVE, "supply a Bochs ZIP")
class SerialBoards(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(prefix="Bochs, test ")))
        self.folder = self.root/"nocturne"/"x86_64"
        with ZipFile(ARCHIVE) as archive:
            guide = archive.read("nocturne/README.txt")
            if selected := os.environ.get("NOCTURNE_VESPER_RELEASE"):
                self.assertIn(json.loads(selected)["revision"].encode(), guide)
            self.assertIn(b"python3 -I x86_64/boot.py --la57", guide)
            files = {"boot.py", "reset.bin", "board.bin", "board-la57.bin",
                     "session.txt", "session-la57.txt"}
            self.assertCountEqual(archive.namelist(), ["nocturne/README.txt"] +
                                  ["nocturne/x86_64/"+f for f in files | {"SHA256SUMS"}])
            archive.extractall(self.root)
        self.assertCountEqual((self.folder/"SHA256SUMS").read_text().splitlines(),
                              [f"{sha256((self.folder/f).read_bytes()).hexdigest()}  {f}" for f in files])
        self.assertEqual((self.folder/"reset.bin").stat().st_size, 65536)

    def launch(self, la57):
        cmd = [sys.executable, "-I", self.folder/"boot.py"]
        if la57:
            cmd.append("--la57")
        return subprocess.run(cmd, cwd=self.root, capture_output=True, timeout=150,
                              input=b'prism sysinfo\nframe put "evening star"\nprism vscan e\nexit\n')

    def test_boot(self):
        before = {p: p.read_bytes() for p in self.folder.iterdir()}
        for la57 in (False, True):
            result = self.launch(la57)
            self.assertEqual(result.returncode, 0, result.stderr)
            saved = self.folder/("session-la57.txt" if la57 else "session.txt")
            for trace in (result.stdout, before[saved]):
                self.assertIn(b"Translation  PCID  INVPCID\n", trace)
                self.assertEqual(b"Isolation  CET SHSTK IBT\n" in trace, la57)
                self.assertEqual(b"Isolation  PKRU\n" in trace, la57)
                self.assertIn(f"ISA:      x86_64  PML{5 if la57 else 4}  CPL3\n".encode(), trace)
                self.assertTrue(trace.endswith(b"Nucleus  donation retired\n"))
            self.assertIn(b"matches=2 0 2\n", result.stdout)
        self.assertEqual(before, {p: p.read_bytes() for p in self.folder.iterdir()})

    def test_changed_image(self):
        for name in ("board.bin", "board-la57.bin", "reset.bin"):
            image = self.folder/name
            original = image.read_bytes()
            image.write_bytes(bytes([original[0] ^ 1])+original[1:])
            result = self.launch(name == "board-la57.bin")
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"changed Bochs image "+name.encode(), result.stderr)
            self.assertEqual(result.stdout, b"")
            image.write_bytes(original)


if __name__ == "__main__":
    unittest.main(verbosity=2)

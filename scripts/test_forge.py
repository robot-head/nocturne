"""Regeneration, independent table agreement and negative Forge controls."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

import wasmtime as w

from forge import FORGE, ROOT, VESPER, build, generate, registers, syscalls
from forge_host import FUEL, invoke


class Forge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.component = build("nucleus/forge", component=True)

    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))

    def test_rebuild(self):
        for path, data in generate(self.component).items():
            self.assertEqual(path.read_bytes(), data)

    def test_supervisor(self):
        out = self.folder/"expanded.ves"
        for entry, fuel in (("MAGIC", 1), ("dispatch", 0), ("QUEUE_NUM", FUEL+1),
                            ("MISSING", FUEL), ("MAGIC ", FUEL), ("MAGIC\n", FUEL)):
            with self.subTest(entry=entry, fuel=fuel):
                with self.assertRaises((ValueError, w.Trap, w.WasmtimeError)):
                    invoke(self.component, entry, self.folder, fuel)
                self.assertFalse(out.exists())
        invoke(self.component, "CAPACITY_HIGH", self.folder, FUEL)
        self.assertEqual(out.read_bytes(), b"260")
        with self.assertRaises(FileExistsError):
            invoke(self.component, "QUEUE_NUM", self.folder, FUEL)
        self.assertEqual(out.read_bytes(), b"260")

    def test_closed(self):
        path = self.folder/"macro.wasm"
        for data in (b"", w.wat2wasm("(module)"),
                     w.wat2wasm('(component (import "ambient" (func)))')):
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                invoke(path, "MAGIC", self.folder, FUEL)
        self.assertFalse((self.folder/"expanded.ves").exists())

    def test_explicit_only(self):
        path = self.folder/"raw.ves"
        path.write_bytes((FORGE/"dispatch.ves.in").read_bytes())
        result = subprocess.run([VESPER, "check", path, "--json"],
                                capture_output=True, timeout=90)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("E0145", [r["code"] for r in json.loads(result.stdout)])

    def test_independent_tables(self):
        data = (FORGE/"data/virtio.svd").read_bytes()
        for old, new in ((b"MAGIC", b"VERSION"), (b">0<", b">4<"), (b">4<", b">4096<"),
                         (b">4<", b">3<"), (b">4<", b">01<"), (b"read-only", b"rw"),
                         (b"0x10001000", b"0x10000000")):
            self.assertIn(old, data)
            with self.assertRaises(ValueError):
                registers(data.replace(old, new, 1))
        rows = (FORGE/"data/syscalls.tbl").read_text()
        source = (ROOT/"nucleus/src/lib.ves").read_text()
        for value in ("0", "65536", "2", "42", "1 ", "1\nFail 6", ""):
            with self.assertRaises(ValueError):
                syscalls(rows.replace(" 1", " "+value, 1), source)


if __name__ == "__main__":
    unittest.main(verbosity=2)

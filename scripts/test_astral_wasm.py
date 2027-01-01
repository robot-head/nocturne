"""Signed, zero-ceiling guest deployment with a fresh proof after reopen."""
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from wasmtime import wat2wasm
from astral_manifest import BITS
from astral_store import Store, initialize
from astral_wasm import build, launch
from castore import Archive, encode
from prism_vault import Vault
from rv64 import ROOT
from test_identity import invoke
from vpkg import Publisher, write


class Guest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory()))
        self.vault = self.enterContext(Vault(self.tmp))
        self.vault.run("create", "user")
        self.store = self.tmp/"store"
        cap = BITS["FsRead"]
        initialize(self.store, [Publisher(self.vault.run("public", "user"), cap)],
                   policy=cap, arch="rv64")
        self.data = bytes(wat2wasm((ROOT/"examples/lumen/count.wat").read_text()))

    def sign(self, archive):
        packet = BytesIO()
        write(packet, archive, self.vault, "user", 0)
        return packet.getvalue()

    def test_closed(self):
        archive = build(self.data, "@local/guest", args=(7,))
        with Store(self.store) as store:
            for filename, before, after in (
                    (b"guest.wasm", b"\0asm", b"-asm"),
                    (b"Loom.toml", b"[]", b'["FsRead"]'),
                    (b"guest.toml", b"args = [7]", b'args = ["7"]')):
                files = []
                for name, row in archive.index.entries.items():
                    content = archive.read(name)
                    if filename == name:
                        self.assertIn(before, content)
                        content = content.replace(before, after)
                    files.append((name, row.mode, content))
                pkg, _ = store.stage(self.sign(Archive(encode(files))))
                with self.assertRaises((PermissionError, ValueError)):
                    store.activate(pkg.number)
                self.assertEqual(store.profiles["system"].epoch, 0)
        with self.assertRaises(ValueError):
            build(bytes(wat2wasm('(module (import "host" "read" (func)))')), "@local/bad")

    def test_switch(self):
        raw = invoke("astral", "wasm", "--vault", self.tmp, "--key", "user",
                     "--name", "@local/guest", "--arg", "7", data=self.data)
        with Store(self.store) as store:
            staged, added = store.stage(raw)
            self.assertTrue(added)
            self.assertEqual(staged.manifest.identity.cbom, 0)
            self.assertEqual(store.profiles["system"].current, 0)
            receipt = store.activate(staged.number)
            row, = receipt["proof"]["guests"]
            self.assertEqual((row["controls"], row["arch"]), (42, "rv64"))
            self.assertEqual(receipt["proof"]["solver_closure"]["controls"], 42)
            result = launch(store)
            self.assertEqual((result.value, result.status), (42, "ok"))
            self.assertEqual(result.receipt.binding, row["binding"])
            head = store.profiles["system"]
        with Store(self.store) as store:
            with patch.dict(os.environ, VESPER_LOGOS42_ROOT="/no-logos"):
                with self.assertRaises((PermissionError, FileNotFoundError)):
                    launch(store)
            self.assertFalse(store._admissions)
            self.assertEqual(store.profiles["system"], head)
        executed = subprocess.check_output([ROOT/"bin/astral", "run", self.store], timeout=900)
        result = json.loads(executed)
        self.assertEqual((result["value"], result["binding"]), (42, row["binding"]))
        with Store(self.store) as store:
            self.assertEqual(store.profiles["system"], head)


if __name__ == "__main__":
    unittest.main(verbosity=2)

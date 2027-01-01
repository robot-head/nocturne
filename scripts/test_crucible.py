"""Offline development inputs, stable identities and actual fault-backed reads."""
from io import BytesIO
import json
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import unittest

from astral_store import Store, Publisher, initialize
from castore import Archive, encode, PAGE
from crucible import Catalog, lock, package, TOOLS
from prism_vault import Vault
from rv64 import ROOT
from test_identity import invoke
from vpkg import write

TOML = b"""[package]
name = "@local/sandbox"
version = "0.2.0"
edition = "2026"
capability_ceiling = []
"""
HEADER = (ROOT/"nucleus/rv64/sys/virt.vsys").read_bytes()
BODY = b"A"*PAGE+b"B"*PAGE+b"C"*PAGE+b"end"


class Tools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parent = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.vault = cls.enterClassContext(Vault(parent))
        cls.vault.run("create", "tool")
        cls.store = parent/"store"
        initialize(cls.store, [Publisher(cls.vault.run("public", "tool"), 0)])
        cls.pins = {}
        with Store(cls.store) as store:
            for role in TOOLS:
                if role == "headers":
                    root = "include/virt.vsys"
                    items = [("include", 13, b""), (root, 1, HEADER)]
                else:
                    root = "bin/"+role
                    items = [("bin", 13, b""), (root, 5, BODY), ("empty", 1, b"")]
                data = package(role, "@tools/"+role, "0.1.0", root, items)
                pkg, fresh = store.stage(cls.sign(data))
                cls.pins[role] = pkg.manifest.root.hex()
            cls.pinned = lock(store, TOML, cls.pins)

    @classmethod
    def sign(cls, arch):
        buf = BytesIO()
        write(buf, arch, cls.vault, "tool", 0)
        return buf.getvalue()

    def setUp(self):
        self.work = Path(self.enterContext(TemporaryDirectory()))
        (self.work/"Loom.toml").write_bytes(TOML)
        (self.work/"Loom.lock").write_bytes(self.pinned)

    def test_access(self):
        store = self.enterContext(Store(self.store))
        cat = Catalog(store)
        head = store.fs.generation
        cold = self.enterContext(cat.workspace(self.work))
        before = store.shards.pages
        warm = self.enterContext(cat.workspace(self.work))
        self.assertEqual(before, store.shards.pages)
        self.assertEqual(warm.summary()["components"], cold.summary()["components"])
        samples = []
        for _ in range(101):
            with cat.workspace(self.work) as view:
                samples.append(view.open_ns)
                self.assertFalse(view.resident)
        samples.sort()
        print("Crucible open ns, cold / warm median / p99", cold.open_ns,
              samples[50], samples[99], flush=True)
        self.assertEqual(before, store.shards.pages)
        self.assertEqual((warm.resident, cold.resident), (0, 0))
        self.assertEqual(warm.entries(""), TOOLS)
        self.assertEqual(warm.entries("vesper/bin"), ("vesper",))
        self.assertEqual(warm.read("vesper/empty", 0, 55), b"")
        path = "vesper/bin/vesper"
        self.assertEqual(warm.read(path, PAGE-1, 2), b"AB")
        self.assertEqual(warm.resident, PAGE*2)
        count = store.shards.pages
        self.assertEqual(warm.read(path, 0, PAGE*2), BODY[:PAGE*2])
        self.assertEqual(count, store.shards.pages)
        self.assertEqual(warm.read(path, PAGE*3, 32), b"end")
        self.assertEqual(warm.read(path, PAGE*4, 23), b"")
        self.assertEqual(warm.read("headers/include/virt.vsys", 0, 1 << 20), HEADER)
        self.assertEqual(cold.resident, 0)
        for bad in ("", "prism", "vesper/bin", "bin", "lean/../prism", "/etc/hosts"):
            with self.assertRaises((OSError, ValueError)):
                warm.read(bad, 0, 3)
        with self.assertRaises(PermissionError):
            store.activate(self.pins["vesper"])
        self.assertEqual(head, store.fs.generation)
        warm.close()
        with self.assertRaises(ValueError):
            warm.read(path, 0, 1)

    def test_integrity(self):
        store = self.enterContext(Store(self.store))
        cat = Catalog(store)
        with cat.workspace(self.work):
            pass
        old = self.pins["vesper"].encode()
        for pin in (self.pinned.replace(b"0.1.0", b"1.1.0", 1),
                    self.pinned.replace(old, self.pins["prism"].encode()),
                    self.pinned.replace(old, b"0"*64),
                    self.pinned.replace(b'publisher = "', b'publisher = "ab', 1),
                    self.pinned+b'exec = "/bin/true"\n'):
            with self.assertRaises((ValueError, FileNotFoundError)):
                cat.open(TOML, pin)
        with self.assertRaises(ValueError):
            cat.open(TOML+b"\n", self.pinned)
        temp = self.work/"Loom.toml"
        temp.rename(self.work/"original")
        temp.symlink_to("original")
        with self.assertRaises((ValueError, OSError)):
            cat.workspace(self.work)

    def test_metadata(self):
        files = [("bin", 13, b""), ("bin/vesper", 5, BODY)]
        archive = package("vesper", "@tools/tool", "0.1.0", "bin/vesper", files)
        store = self.enterContext(Store(self.store))
        for mode, ceiling in ((5, b"[]"), (1, b'["Isa"]')):
            items = files[:1]+[("bin/vesper", mode, BODY), ("Loom.lock", 1, archive.read("Loom.lock")),
                              ("Loom.toml", 1, archive.read("Loom.toml").replace(
                                  b"ceiling = []", b"ceiling = "+ceiling))]
            with self.assertRaises(ValueError):
                store.stage(self.sign(Archive(encode(items))))

    def test_pack(self):
        payload = self.work/"tool"
        (payload/"bin").mkdir(parents=True)
        (payload/"bin/vesper").write_bytes(BODY)
        (payload/"empty").touch()
        raw = invoke("crucible", "pack", "vesper", payload, "--name", "@tools/vesper",
                     "--vault", self.store.parent, "--key", "tool")
        with Store(self.store) as store:
            known, added = store.stage(raw)
            self.assertFalse(added)
            self.assertEqual(known.manifest.root.hex(), self.pins["vesper"])

    def test_cli(self):
        cmd = ["crucible", "lock", self.work, "--store", self.store]
        for role, key in self.pins.items():
            cmd.extend(["--"+role, key])
        self.assertEqual(invoke(*cmd), self.pinned)
        self.assertEqual(invoke("crucible", "read", self.work, "headers/include/virt.vsys",
                                "--store", self.store), HEADER)
        data = json.loads(invoke("crucible", "inspect", self.work, "--store", self.store))
        self.assertEqual(data["transferred_pages"], 0)

    def test_linux_view(self):
        try:
            from crucible_fuse import Tree
        except ImportError:
            self.skipTest("install mfusepy and libfuse3 for Linux mount tests")
        store = self.enterContext(Store(self.store))
        ws = self.enterContext(Catalog(store).workspace(self.work))
        fs = Tree(ws)
        self.assertTrue(stat.S_ISDIR(fs.getattr("/")["st_mode"]))
        self.assertIn("lean", fs.readdir("/", 0))
        path = "/lean/bin/lean"
        self.assertEqual(fs.getattr(path)["st_mode"], stat.S_IFREG | 0o400)
        self.assertEqual(fs.read(path, 4, PAGE-2, fs.open(path, os.O_RDONLY)), b"AABB")
        for flag in (os.W_OK, os.X_OK):
            with self.assertRaises(OSError):
                fs.access(path, flag)
        for flag in (os.O_CREAT, os.O_RDWR, os.O_WRONLY, os.O_TRUNC):
            with self.assertRaises(OSError):
                fs.open(path, flag)


if __name__ == "__main__":
    unittest.main(verbosity=2)

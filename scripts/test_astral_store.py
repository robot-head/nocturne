from io import BytesIO
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from astral_manifest import ALL_CAPS, BITS, load
from astral_store import Publisher, Store, initialize
from castore_hash import digest
from prism_vault import Vault
from test_astral_manifest import pinned, require, tree
from vpkg import write


class Generations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.vault = cls.enterClassContext(Vault(cls.home))
        cls.vault.run("create", "local")
        cls.public = cls.vault.run("public", "local")
        cls.vault.run("create", "outside")
        cls.base = tree("base", ["Isa"], payload=[("file", 1, b"base")])
        cls.system = tree("system", ["Isa"], kind="system", deps=require("base", ["Isa"]),
                          lock=pinned("base", load(cls.base)), payload=[("config", 1, b"first")])
        cls.new = tree("system", ["Isa"], kind="system", deps=require("base", ["Isa"]),
                       lock=pinned("base", load(cls.base)), payload=[("config", 1, b"second")])

    def setUp(self):
        self.work = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.work/"astral"
        initialize(self.path, [Publisher(self.public, ALL_CAPS)], policy=BITS["Isa"])

    def pack(self, data, *, stamp=42, key="local"):
        result = BytesIO()
        write(result, data, self.vault, key, stamp)
        return result.getvalue()

    def test_rollback(self):
        with Store(self.path) as db:
            first, _ = db.stage(self.pack(self.system))
            with self.assertRaises(FileNotFoundError):
                db.activate(first.number)
            self.assertEqual(db.profiles["system"].epoch, 0)
            lib, _ = db.stage(self.pack(self.base))
            first_generation = db.fs.generation
            previous = db.status()
            prior, added = db.stage(self.pack(self.base, stamp=888))
            self.assertFalse(added)
            self.assertEqual(db.status(), previous)
            self.assertEqual(prior.header.stamp, 42)
            self.assertEqual(prior.number, lib.number)
            proposal = db.activate(first.number, preview=True)
            self.assertEqual(proposal["closure"], [2, 1])
            self.assertEqual(db.fs.generation, first_generation)
            receipt = db.activate(first.header.root.hex(), expected=0)
            self.assertEqual(receipt["epoch"], 1)
            self.assertEqual(db.fs.generation, first_generation+1)
            with self.assertRaises(ValueError):
                db.activate(lib.number, expected=0)
            self.assertEqual(db.package("current").tree.read("config"), b"first")
            newer, _ = db.stage(self.pack(self.new))
            db.activate(newer.number)
        with Store(self.path) as db:
            self.assertEqual(db.package("current").tree.read("config"), b"second")
            self.assertEqual(db.activate()["epoch"], 3)
            self.assertEqual(db.package("current").tree.read("config"), b"first")

    def test_policy(self):
        with Store(self.path) as db:
            with self.assertRaises(PermissionError):
                db.stage(self.pack(self.base, key="outside"))
            with self.assertRaises(ValueError):
                db.stage(self.pack(tree("extra", ["Pulse"])))
            self.assertFalse(db.rows)
        path = self.work/"issuer"
        initialize(path, [Publisher(self.public, 0)], policy=ALL_CAPS)
        with Store(path) as db:
            with self.assertRaises(ValueError):
                db.stage(self.pack(self.base))
        with self.assertRaises(FileExistsError):
            initialize(path, [Publisher(self.public, 0)])

    def test_privileged_denied(self):
        data = b"not an audited native image"
        h = digest(data).hex()
        native = tree("app", ["Isa"], kind="application", config='arch="rv64"\nentry="app"',
                      lock=f'[files]\napp="{h}"\n[proof]\nmodel="app"\ntext="{h}"',
                      payload=[("app", 5, data)])
        with Store(self.path) as db:
            pkg, _ = db.stage(self.pack(native))
            with self.assertRaises((PermissionError, ValueError)):
                db.activate(pkg.number)
            self.assertEqual(db.profiles["system"].epoch, 0)

    def test_interrupted_publication(self):
        with Store(self.path) as db:
            db.stage(self.pack(self.base))
            db.stage(self.pack(self.system))
            db.activate(1)
        for event, number in [("data", 1), ("data-sync", 1), ("commit", 1), ("commit-sync", 2)]:
            path = self.work/event
            shutil.copytree(self.path, path)

            def stop(phase, *_):
                if phase == event:
                    raise InterruptedError(event)

            with Store(path, observe=stop) as db:
                with self.assertRaises(InterruptedError):
                    db.activate(2)
            with Store(path) as db:
                self.assertEqual(db.package("current").number, number)
                self.assertEqual(db.profiles["system"].epoch, number)


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Keystone uses a throwaway keyring and two signed test profiles only."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from astral_manifest import ALL_CAPS, BITS, load
from astral_store import Publisher, Store, initialize
from glass_desktop import Desktop, KEYSTONE, FOLIO
from key_service import identifier
from keystone import compare, engine
from prism_vault import Vault
from test_astral_manifest import pinned, require, tree
from test_glass_desktop import options
from vpkg import write


class Profiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.ring, cls.path = root/"test", root/"store"
        cls.ring.mkdir(mode=0o700)
        with Vault(cls.ring) as vault:
            vault.run("create", "hidden_test_label")
            public = vault.run("public", "hidden_test_label")
            cls.identity = identifier(public)
            vault.run("import", "copy", public)
            initialize(cls.path, [Publisher(public, ALL_CAPS)], policy=ALL_CAPS)
            with Store(cls.path) as db:
                base = tree("base", ["Isa"])
                before = tree("desktop", ["Isa", "NetBroker"], kind="system")
                after = tree("desktop", ["Isa", "Conduit"], kind="system",
                             deps=require("base", ["Isa"]), lock=pinned("base", load(base)))
                for index, package in enumerate((base, before, after)):
                    data = BytesIO()
                    write(data, package, vault, "hidden_test_label", index)
                    item, _ = db.stage(data.getvalue())
                    if index:
                        db.activate(item.number)

    def desktop(self, *, store=True, vault=True):
        args = options()
        args.app, args.admin = "keystone", True
        args.store = self.path if store else None
        args.vault = self.ring if vault else None
        return self.enterContext(Desktop(args, 1024, 724))

    def test_masks(self):
        self.assertEqual(compare(BITS["Isa"], BITS["Gpu"], ALL_CAPS), (("Gpu",), ("Isa",), ()))
        with self.assertRaises(ValueError):
            compare(1, 4, 3)
        for a, b in ((0, 0), (1, 1), (1, 2), (2**64-1, 2**64-1)):
            for x in range(3):
                for k in range(3):
                    self.assertEqual(engine().call("visible", a, b, x, k),
                                     bool(a and a == b and x == 1 and k == 1))

    def test_heads(self):
        with patch("calculus.lean_batch", side_effect=AssertionError):
            d = self.desktop(vault=False)
            app = d.apps[KEYSTONE]
            m = app.model
            store = d.console.runtime.services.store
            m.refresh(wait=True)
            base = store.fs.generation
            self.assertEqual(m.head["delta"], (("+", "Conduit"), ("−", "NetBroker"), ("=", "Isa")))
            self.assertEqual(m.head["previous"]["number"], 2)
            self.assertEqual(m.head["current"]["packages"], 2)
            self.assertFalse(m.head["live"] or m.head["roots"])
            self.assertIsNone(store.timeline("system", m.head["stamp"]))
            d.scene().finish()
            d.key("tab")
            m.refresh(wait=True)
            self.assertFalse(m.head["current"])
            self.assertEqual(m.slot, "CacheEvict")
            d.key("left")
            m.refresh(wait=True)
            self.assertEqual(m.head["epoch"], 2)
            d.key("f12")
            self.assertFalse(m.serial or m.keys)
            d.key("escape")
            self.assertEqual(store.fs.generation, base)
            with self.assertRaises(AssertionError):
                store.activate()
            self.assertEqual(store.fs.generation, base)

    def test_inventory(self):
        d = self.desktop()
        app = d.apps[KEYSTONE]
        m = app.model
        m.refresh(wait=True)
        self.assertIsNone(m.keys)
        d.key("f12")
        m.refresh(wait=True)
        self.assertEqual(m.keys, (self.identity,))
        self.assertEqual(m.head["current"]["publisher"], self.identity)
        self.assertFalse(app.has_selection())
        with patch.object(app, "inventory", wraps=app.inventory) as paint:
            d.scene().finish()
            paint.assert_called_once()
            d.desk.focus(FOLIO)
            d.scene().finish()
            paint.assert_called_once()
            self.assertIsNone(m.keys)
        d.key("escape")
        d.show(KEYSTONE)
        d.key("f12")
        m.refresh(wait=True)
        self.assertEqual(m.keys, (self.identity,))
        d.console.runtime.run("cap [@admin=wallet] --rights=0")
        d.scene().finish()
        self.assertFalse(m.serial or m.keys or m.head)
        self.assertIsNone(m.request)
        self.assertEqual(app.badge(), "[store:none]")

    def test_late_result(self):
        d = self.desktop(store=False)
        d.key("f12")
        app = d.apps[KEYSTONE]
        m = app.model
        self.assertTrue(m.request)
        d.key("f12")
        self.assertIsNone(m.request)
        m.refresh(wait=True)
        self.assertIsNone(m.keys)
        self.assertFalse(app.has_selection())
        d.resize(640, 440)
        d.scene().finish()

    def test_invalid(self):
        tmp = Path(self.enterContext(TemporaryDirectory()))
        with Vault(tmp) as vault:
            self.assertEqual(vault.identities(), ())
            (tmp/"error.nvk").write_bytes(b"not a key")
            with self.assertRaises(PermissionError) as error:
                vault.identities()
            self.assertNotIn("error.nvk", str(error.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)

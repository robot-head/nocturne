"""Exercise the signed extension boundary, including the real proof and execution."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from wasmtime import wat2wasm

import astral_wasm
from astral_store import Publisher, Store, initialize
from atelier_extension import EXPORT, SLOTS, Region, propose, unpack
from prism_vault import Vault
from rv64 import ROOT
from sumtree import SumTree
from vpkg import write


class Extension(unittest.TestCase):
    def setUp(self):
        self.tree = SumTree.from_text("🌙 old 🛠")
        self.region = Region(self.tree, 5, 8)

    def test_ranges(self):
        self.assertEqual(self.region.args(), (3, 0x646c6f, *(0,)*7))
        self.assertEqual(Region(self.tree, 0, 4).args()[1], int.from_bytes("🌙".encode(), "little"))
        self.assertEqual(unpack(0), "")
        self.assertIsNone(unpack(2**64-1))
        self.assertEqual(unpack(4 << 56 | int.from_bytes("🌙".encode(), "little")), "🌙")
        for word in (-1, 2**64, 8 << 56, 1 << 56 | 255, 1 << 56 | 256, True):
            with self.assertRaises(ValueError):
                unpack(word)
        for r in (Region(self.tree, 1, 3), Region(self.tree, 1, 9),
                  Region(self.tree, 5, 4), Region(SumTree.from_text("a"*65), 0, 65)):
            with self.assertRaises((ValueError, IndexError)):
                r.args()

    def test_sign_and_run(self):
        path = Path(self.enterContext(TemporaryDirectory()))
        vault = self.enterContext(Vault(path))
        vault.run("create", "extension")
        initialize(path/"store", [Publisher(vault.run("public", "extension"), 0)])
        store = self.enterContext(Store(path/"store"))
        code = (ROOT/"examples/atelier/rename.wat").read_text()

        def sign(program, args):
            archive = astral_wasm.build(bytes(wat2wasm(program)), "@local/rename",
                                        export=EXPORT, args=args)
            out = BytesIO()
            write(out, archive, vault, "extension", 0)
            return store.stage(out.getvalue())[0].manifest.root

        root = sign(code, SLOTS)
        for invalid in (sign(code, (1, *SLOTS[1:])), sign(code.replace("(param i64", "(param i32")
                .replace("0 i64.const 3 i64.eq", "0 i32.const 3 i32.eq"), SLOTS), "current"):
            with self.assertRaises(ValueError):
                propose(store, invalid, (self.region,))
        with self.assertRaises(FileNotFoundError):
            propose(store, bytes(32), (self.region,))
        before = store.fs.generation
        one, two = propose(store, root, (self.region, Region(self.tree, 0, 4)))
        self.assertEqual(one.replacement, "sum")
        self.assertEqual(one.apply(self.tree).text(), "🌙 sum 🛠")
        self.assertIsNone(two.replacement)
        self.assertIs(two.apply(self.tree), self.tree)
        self.assertNotEqual(one.binding, two.binding)
        self.assertEqual(one.package, root.hex())
        with self.assertRaises(ValueError):
            one.apply(self.tree.splice(1, 0, "."))
        self.assertEqual(self.tree.text(), "🌙 old 🛠")
        self.assertEqual(store.fs.generation, before)
        self.assertFalse(store.profiles["system"].current)


if __name__ == "__main__":
    unittest.main(verbosity=2)

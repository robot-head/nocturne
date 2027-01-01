from dataclasses import replace
import unittest

from blake3 import blake3
from wasmtime import wat2wasm

from wasm_plan import Limits, Refused, plan
from wasm_proof import THEOREMS, binding, model, replay


class Proof(unittest.TestCase):
    def setUp(self):
        self.module = plan(bytes(wat2wasm('''(module
            (memory 1) (table 3 8 funcref)
            (func $f (result i32) i32.const 40)
            (elem (i32.const 2) $f)
            (data (i32.const 3) "abc") (data (i32.const 4) "X")
            (data (i32.const 8) "example user string"))''')))
        self.image = blake3(b"sandbox model fixture").digest()

    def test_coverage(self):
        receipt = replay(self.module, self.image)
        self.assertEqual(receipt.evidence.audit.theorems, tuple(sorted(THEOREMS)))
        self.assertEqual(receipt.evidence.closure.roots, THEOREMS)
        self.assertEqual(receipt.evidence.closure.controls, 42)
        self.assertNotIn("sorryAx", receipt.evidence.audit.axioms)
        self.assertEqual(receipt.binding, binding(self.module, self.image).hex())

    def test_binding(self):
        m, image = self.module, self.image
        token = binding(m, image)
        src = model(m, token)
        self.assertNotIn(b"example user string", src)
        self.assertNotEqual(binding(m, bytes(32)), token)
        self.assertNotEqual(binding(replace(m, limits=Limits(fuel=1)), image), token)
        for forged in (replace(m, segments=m.segments[::-1]), replace(m, functions=0),
                       replace(m, table=replace(m.table, present=False))):
            self.assertNotEqual(binding(forged, image), token)
            with self.assertRaises(Refused):
                replay(forged, image)
        with self.assertRaises(Refused):
            binding(replace(m, data=m.data[:-1]), image)
        with self.assertRaises(Refused):
            binding(m, b"")
        with self.assertRaises(Refused):
            model(replace(m, memory=replace(m.memory, present="false")), token)


if __name__ == "__main__":
    unittest.main(verbosity=2)

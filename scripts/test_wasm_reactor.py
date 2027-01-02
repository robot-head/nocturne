"""Test memory, fuel and proof boundaries of the compatibility engine."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from wasmtime import wat2wasm

from wasm_reactor import Reactor
from wasm_plan import Limits, Refused

LOOP = """(module
    (memory (export "memory") 1)
    (func (export "address") (param i32) (result i32)
      local.get 0 i32.const 32 i32.mul)
    (func (export "decode") (param $op i32) (param i32 i32) (result i32)
      local.get $op i32.const 1 i32.eq
      if (loop br 0) end
      local.get $op i32.const 2 i32.eq
      if i32.const 65520 return end
      local.get $op i32.const 3 i32.eq
      if i32.const -1 return end
      local.get $op i32.const 4 i32.eq
      if i32.const 1 memory.grow i32.const -1 i32.ne if unreachable end end
      i32.const 32 i32.const 32 i32.load8_u i32.const 0 i32.load8_u
      i32.add i32.store8
      i32.const 1))"""


class Engines(unittest.TestCase):
    def test_guest(self):
        with Reactor(bytes(wat2wasm(LOOP)), limits=Limits(pages=1, fuel=250)) as guest:
            for opcode in (1, 2, 3):
                with self.assertRaises(Refused):
                    guest.dispatch(opcode, b"*")
            with self.assertRaises(Refused):
                guest.dispatch(4, bytes(33))
            # Fresh fuel, fresh memory, and growth refused by the store.
            reply = guest.dispatch(4, b"*")
            self.assertEqual(reply.data, b"*")
            self.assertEqual(guest.dispatch(4, b"*"), reply)
            self.assertTrue(0 < reply.remaining < 250)
            turns = [(4, b"*", 0)]*2
            results = list(guest.series(turns, instructions=500))
            self.assertEqual([r.data for r in results], [b"*", b"T"])
            self.assertEqual(guest.dispatch(4, b"*"), reply)
            with self.assertRaises(Refused):
                list(guest.series(turns, instructions=250-reply.remaining))
            with patch.object(guest, "receipt", replace(guest.receipt, binding="0"*64)):
                with self.assertRaises(Refused):
                    guest.dispatch(4, b"*")
        with self.assertRaises(Refused):
            guest.dispatch(4, b"*")

    def test_replay_mandatory(self):
        with patch("wasm_proof.replay", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                Reactor(bytes(wat2wasm(LOOP)))
            for source in ('(module)', '(module (memory (export "memory") 1))',
                           LOOP.replace('i32.const 32 i32.mul', 'i64.extend_i32_u i64.const 32 i64.mul')
                           .replace('(result i32)', '(result i64)', 1),
                           LOOP.replace('(module', '(module (import "wasi" "fd_write" (func))')):
                with self.assertRaises(Refused):
                    Reactor(bytes(wat2wasm(source)))


if __name__ == "__main__":
    unittest.main(verbosity=2)

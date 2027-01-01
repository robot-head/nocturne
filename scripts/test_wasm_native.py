"""Closed integer Wasm, certified code generation and differential fixtures."""
from dataclasses import replace
import os
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import wasmtime as wasm
from wasmtime import wat2wasm
from test_identity import invoke
from rv64 import ROOT
from oxbow import Volume, format_volume
from wasm_plan import Limits, Refused, plan, engine
from wasm_lower import translate
import wasm_native as native
from wasm_native import Task, TARGETS, run_all

LOOP = r'''
(module
  (type $t (func (param i32) (result i32)))
  (memory 1 2) (table 1 1 funcref)
  (func $f (type $t) (param i32) (result i32) local.get 0 i32.const 1 i32.add)
  (elem (i32.const 0) $f)
  (data (i32.const 0) "\05\00") (data (i32.const 0) "\06")
  (func (export "main") (result i32)
    (local i32) i32.const 0 i32.load local.set 0
    (loop i32.const 32 i32.const 32 i32.load i32.const 7 i32.add i32.store
          local.get 0 i32.const 1 i32.sub local.tee 0 br_if 0)
    i32.const 32 i32.load i32.const 1 i32.sub i32.const 0 call_indirect (type $t)))
'''


def binary(program):
    return bytes(wat2wasm(program))


def case(ops, *, setup="", result="i32", **kwargs):
    return Task(binary(f'(module {setup} (func (export "main") (result {result}) {ops}))'), **kwargs)


def reference(task):
    # Independent engine, only on our own already certified test fixtures.
    with engine() as vm, wasm.Store(vm) as store:
        store.set_limits(memory_size=task.limits.pages*65536, table_elements=task.limits.slots,
                         instances=1, tables=1, memories=1)
        store.set_fuel(task.limits.fuel)
        with wasm.Module(vm, task.binary) as module:
            instance = wasm.Instance(store, module, [])
            fn = instance.exports(store)[task.export]
            width = 32 if fn.type(store).results[0] == wasm.ValType.i32() else 64
            return fn(store, *task.args) & ((1 << width)-1)


class Native(unittest.TestCase):
    def test_decode(self):
        data = plan(binary(LOOP))
        text = translate(data)
        self.assertIn(b"load_bytes(in ram", text)
        self.assertIn(b"store_bytes(inout ram", text)
        self.assertNotIn(b"$f", text)
        for module in (
            '(module (func (export "main") (result f32) f32.const 42))',
            '(module (func (export "main") (result i32) call 0))',
            '(module (func (export "main")))',
            '(module (func (export "main") (result i32) (local i32) f32.const 0 i32.reinterpret_f32))',
            '(module (func (export "other") (result i32) i32.const 0))',
        ):
            with self.subTest(module=module), self.assertRaises(Refused):
                translate(plan(binary(module)))
        data = plan(binary('(module (func (export "main") (param i32) (result i32) local.get 0))'))
        for value in (-(1 << 31)-1, True, "name", 0x100000000):
            with self.assertRaises(Refused):
                translate(data, args=(value,))

    def test_local(self):
        image = Path(self.enterContext(TemporaryDirectory()))/"disk"
        format_volume(image, blocks=96)
        with Volume(image) as fs:
            fs.mkdir("guests")
            fs.write("guests/count.wasm", binary((ROOT/"examples/lumen/count.wat").read_text()))
        args = ("--image", image, "--cwd", "guests", "--wasm", "--arg", "7", "--json", "oxbow:count.wasm")
        before = image.read_bytes()
        for option in (("--local-origin", "http://127.0.0.1:5000"), ("--fuel", "0"), ("--export", "absent")):
            self.assertFalse(invoke("lumen", *args, *option, status=1))
        result = json.loads(invoke("lumen", *args))
        self.assertEqual(result["value"], 42)
        self.assertEqual(result["proof"]["controls"], 42)
        self.assertEqual(before, image.read_bytes())

    def test_three_targets(self):
        result = run_all([Task(binary(LOOP), arch=t) for t in TARGETS])
        self.assertEqual([r.value for r in result], [42]*3)
        self.assertEqual(result[0].value, reference(Task(binary(LOOP))))
        self.assertEqual(len({r.image for r in result}), 3)
        self.assertEqual(len({r.receipt.binding for r in result}), 3)
        self.assertEqual(len({r.remaining for r in result}), 1)
        for r in result:
            self.assertEqual(r.receipt.evidence.closure.controls, 42)
            self.assertIn("Sandbox.moduleAccepted2", r.receipt.evidence.closure.roots)

    def test_operators(self):
        arithmetic = Task(binary('''(module
            (global i32 (i32.const 3))
            (func (export "choose") (param i32) (result i32)
               local.get 0 i32.const 0 i32.lt_s
               if (result i32)
                 local.get 0 global.get 0 i32.div_s
               else
                 i32.const 42
               end))'''), "choose", (-7,))
        programs = [
            (arithmetic, "ok", 0xfffffffe),
            (replace(arithmetic, args=(30,)), "ok", 42),
            (case("(block (result i32) i32.const 42 i32.const 1 br_if 0 drop i32.const 0)"), "ok", 42),
            (case("(block (result i32) i32.const 42 i32.const 1 br_table 0 0 0)"), "ok", 42),
            (case("i64.const -1 i64.const 1 i64.rotl i64.const 5 i64.add", result="i64"), "ok", 4),
            (case("i32.const 1 memory.grow drop memory.size", setup="(memory 1 2)"), "ok", 2),
            (case("i32.const 1 memory.grow", setup="(memory 1 1)"), "ok", 0xffffffff),
            (case("i32.const 65535 i32.load", setup="(memory 1)"), "memory", None),
            (case("i32.const 9 i32.const 0 i32.div_u"), "division by zero", None),
            (case("i32.const -2147483648 i32.const -1 i32.div_s"), "overflow", None),
            (case("i32.const 0 call_indirect (type 0)", setup="(table 1 funcref)"), "indirect call", None),
            (case("unreachable"), "unreachable", None),
            (case("(loop br 0) i32.const 42", limits=Limits(fuel=12)), "fuel", None),
        ]
        for (task, status, expected), got in zip(programs, run_all([p[0] for p in programs]), strict=True):
            self.assertEqual((got.status, got.value), (status, expected))
            if expected is None:
                with self.assertRaises(wasm.Trap):
                    reference(task)
            else:
                self.assertEqual(got.value, reference(task))

    def test_replay_required(self):
        good = case("i32.const 42")
        with patch.object(native, "_run", side_effect=AssertionError("guest ran on failed proof")):
            with patch.dict(os.environ, VESPER_LOGOS42_ROOT="/missing-logos"):
                with self.assertRaises((FileNotFoundError, PermissionError)):
                    run_all([good])
            with self.assertRaises(Refused):
                run_all([good, replace(good, binary=b"not Wasm")])


if __name__ == "__main__":
    unittest.main(verbosity=2)

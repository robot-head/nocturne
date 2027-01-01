import unittest

from wasmtime import wat2wasm
from wasm_plan import Limits, PAGE, Refused, Space, plan


def binary(text):
    return bytes(wat2wasm("(module "+text+")"))


class Sandbox(unittest.TestCase):
    def test_overlap(self):
        blob = binary('''
          (memory 1 3) (table 4 4 funcref)
          (func $a) (func $b)
          (data (i32.const 8) "Hello") (data (i32.const 12) "a!")
          (elem (i32.const 1) $a $b) (elem (i32.const 2) $a)
        ''')
        parsed = plan(blob, Limits(pages=4, slots=5))
        self.assertEqual(parsed.memory, Space(True, 1, 3))
        self.assertEqual(parsed.table, Space(True, 4, 4))
        self.assertEqual([s.table for s in parsed.segments], [True, True, False, False])
        memory, table = parsed.initial()
        self.assertEqual(len(memory), PAGE)
        self.assertEqual(memory[7:15], b"\0Hella!\0")
        self.assertEqual(table, (None, 0, 0, None))
        self.assertEqual(parsed.functions, 2)
        for limits in (Limits(2, 4), Limits(4, 3)):
            with self.assertRaises(Refused):
                plan(blob, limits)

    def test_zero(self):
        empty = plan(binary(""), Limits(0, 0, 1))
        self.assertFalse(empty.memory.present or empty.table.present)
        declared = plan(binary("(memory 0) (table 0 funcref)"), Limits(0, 0, 1))
        self.assertTrue(declared.memory.present and declared.table.present)
        self.assertEqual(declared.initial(), (b"", ()))
        text = '(memory 1) (data (i32.const 65536) "")'
        self.assertEqual(plan(binary(text), Limits(1)).memory, Space(True, 1, 1))

    def test_bad_bounds(self):
        for text in (
            '(memory 1) (data (i32.const 65536) "x")',
            '(memory 1) (data (i32.const -1) "")',
            '(memory 1 1025)', '(memory 1025)', '(memory 0 1 shared)',
            '(table 4097 funcref)', '(table 0 externref)', '(memory i64 1)',
            '(func $f) (table 1 funcref) (elem (i32.const 1) $f)',
            '(import "env" "run" (func))', '(import "env" "ram" (memory 1))',
            '(func $start) (start $start)', '(memory 1) (data "unused")',
            # Vesper validates the plan, Wasmtime rejects the missing result.
            '(func (result i32) nop)',
        ):
            with self.subTest(text=text), self.assertRaises(Refused):
                plan(binary(text))
        for args in ((1, 0, 0), (0, 0, 1 << 25), (0, -1), (1025,), (True,)):
            with self.assertRaises(Refused):
                Limits(*args)

    def test_encoding(self):
        base = binary("")
        section = bytes.fromhex("050401008100")
        self.assertEqual(plan(base+section).memory.initial, 1)
        for part in ("ff", "01", "05808080808000", "058080808010", "050501008100",
                     "050401008100050401008100", "03020100", "02020100", "090101"):
            with self.subTest(part=part), self.assertRaises(Refused):
                plan(base+bytes.fromhex(part))
        with self.assertRaises(Refused):
            plan(bytearray(base))


if __name__ == "__main__":
    unittest.main(verbosity=2)

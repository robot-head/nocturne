import random
import unittest

from atelier_revisions import Interface, Module, Queries

SOURCE = """// α
pub fn add(x: u64) -> u64 eff [] { x +% 1 }
fn helper() -> u64 { 2 }
pub fn point() -> u64 { 3 }
"""


class Revisions(unittest.TestCase):
    def test_isolated_body(self):
        original = Module.read(SOURCE)
        self.assertFalse(original.diagnostics)
        first, helper, last = original.intervals
        source = SOURCE.encode()
        point = source.index(b"1")
        self.assertEqual(original.locate(point), 0)
        next_view = original.edit(point, point+1, "234")
        self.assertTrue(next_view.regional)
        self.assertLess(next_view.parsed_bytes, len(source))
        self.assertEqual(next_view.rope.text(), SOURCE.replace("1", "234"))
        self.assertEqual(original.rope.text(), SOURCE)
        self.assertIs(next_view.exported, original.exported)
        self.assertIs(next_view.intervals[1].item, helper.item)
        self.assertEqual(next_view.intervals[2].at, last.at+2)
        self.assertEqual(next_view.intervals, Module.read(next_view.rope).intervals)
        self.assertIsNot(next_view.intervals[0].item, first.item)
        with self.assertRaises(ValueError):
            original.edit(4, 4, "a")

    def test_fallback(self):
        original = Module.read(SOURCE)
        p = SOURCE.encode().index(b"1")
        broken = original.edit(p, p+1, "(")
        self.assertFalse(broken.regional)
        self.assertTrue(broken.diagnostics)
        self.assertNotEqual(original.exported, broken.exported)
        fixed = broken.edit(p, p+1, "1")
        self.assertEqual(original.exported, fixed.exported)
        self.assertEqual(original.intervals, fixed.intervals)
        # Closing an item and inserting a second function must not be
        # mistaken for a change inside the first body.
        expanded = original.edit(p, p+1, "2 }\npub fn another() -> u64 { 4")
        self.assertFalse(expanded.regional)
        self.assertEqual(len(expanded.intervals), 4)
        self.assertNotEqual(original.exported, expanded.exported)

    def test_edits(self):
        rng = random.Random(42)
        original = Module.read(SOURCE)
        for _ in range(96):
            p = SOURCE.encode().index(b"1")
            part = rng.choice(("/*α*/", "(", "{1}", "3u64", "?", ";", '"', "//", "1\n", " "))
            edit = original.edit(p, p+rng.randrange(2), part)
            full = Module.read(edit.rope)
            self.assertEqual((edit.exported, edit.intervals, edit.diagnostics),
                             (full.exported, full.intervals, full.diagnostics))

    def test_public(self):
        original = Module.read(SOURCE).exported
        self.assertEqual(original, Module.read(SOURCE.replace("helper", "private")).exported)
        self.assertEqual(original, Module.read(SOURCE.replace("x:", "x : ")).exported)
        self.assertNotEqual(original, Module.read(SOURCE.replace("u64", "u32")).exported)
        fuel = Module.read(SOURCE.replace("eff []", "eff [Fuel @<= 1]")).exported
        self.assertEqual(original.signatures, fuel.signatures)
        self.assertNotEqual(original.grades, fuel.grades)
        self.assertNotEqual(Module.read("pub copy struct S { a: u64, }").exported,
                            Module.read("pub copy struct S { a: u32, }").exported)
        a, b = Interface(b"a", b"b"), Interface(b"b", b"a")
        self.assertEqual(a.caller_key, b.caller_key)
        self.assertNotEqual(a, b)

    def test_demand(self):
        index = Queries(lambda item, module, imports: (item.text, tuple(m.exported for m in imports)))
        src = Module.read(SOURCE)
        index.publish("math", src)
        client = Module.read("fn main() -> u64 { add(41) }")
        index.publish("app", client, ("math",))
        before = index.demand("app", 0)
        helper = index.demand("math", 1)
        a = index.demand("math", 0)
        p = SOURCE.encode().index(b"1")
        index.publish("math", src.edit(p, p+1, "2"))
        self.assertIs(before, index.demand("app", 0))
        self.assertIs(helper, index.demand("math", 1))
        self.assertEqual(index.computations, 3)
        self.assertNotEqual(index.demand("math", 0), a)
        index.publish("math", Module.read(SOURCE.replace("u64", "u32")))
        self.assertEqual(index.computations, 4)
        self.assertNotEqual(before, index.demand("app", 0))
        with self.assertRaises(ValueError):
            index.publish("math", src, ("app",))
        with self.assertRaises(ValueError):
            index.publish("math", src, ("unknown",))


if __name__ == "__main__":
    unittest.main(verbosity=2)

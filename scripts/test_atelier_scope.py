import unittest

from atelier_revisions import Module, Queries
from atelier_scope import Symbols, WORD_MAX, analyze

TYPES = """pub linear + pinned + lifo struct Guard { pub cookie: u64, }
pub linear struct Frame { pub index: u64, }
pub contended struct Queue { pub taken: bool, }
"""
EXAMPLE = TYPES+"""fn check(sink top: Guard, in queue: Queue, sink f: Frame, in borrowed: Frame, n: u64)
    -> u64 eff [Fuel @<= 24, Stack @<= 7, EscrowMem @<= 2, Pulse @<= (2, 1), ConstTime @== 1] {
    use model Sv48Radix;
    let next: u64 = n +% 1;
    ?value
}"""


def view(source):
    m = Module.read(source)
    return analyze(m.intervals[-1].item, Symbols(m))


class Scope(unittest.TestCase):
    def test_kinds(self):
        m = Module.read(EXAMPLE)
        self.assertEqual([i.item.name for i in m.intervals], ["Guard", "Frame", "Queue", "check"])
        v = analyze(m.intervals[-1].item, Symbols(m))
        self.assertEqual(v.lanes[0].modes, ("linear", "pinned", "lifo"))
        self.assertEqual(v.lanes[1].modes, ("contended",))
        self.assertEqual(v.header.grade("Pulse").expression, "( 2 , 1 )")
        self.assertEqual(v.header.grade("ConstTime").comparison, "==")
        hole, = v.holes
        self.assertEqual(hole.span.text(m.intervals[-1].item.text), "?value")
        self.assertTrue(hole.direct)
        self.assertEqual((hole.expected, hole.models), ("u64", ("Sv48Radix",)))
        self.assertEqual((hole.fuel, hole.stack), (23, 6))
        self.assertEqual([lane.binding.name for lane in hole.delta], ["top", "f"])
        self.assertEqual(hole.live[-1].binding.name, "next")

    def test_scope(self):
        v = view(TYPES+"""fn sample(sink a: Frame, in q: Queue) -> Frame {
            { let x: u64 = 1; use model Inner; ?first };
            let b = a;
            ?last
        }""")
        first, last = v.holes
        self.assertEqual(first.models, ("Inner",))
        self.assertEqual(last.models, ())
        self.assertEqual([l.binding.name for l in first.live], ["a", "q", "x"])
        self.assertEqual([l.binding.name for l in last.live], ["q", "b"])
        self.assertEqual(last.delta[0].binding.type, "Frame")
        self.assertEqual(last.stack, WORD_MAX)
        self.assertEqual(last.expected, "Frame")
        self.assertFalse(view("fn f(sink opaque: Foreign) -> u64 { ?x }").holes[0].direct)

    def test_shadowing(self):
        v = view(TYPES+"""fn f(sink a: Frame) -> Frame {
            { let a: bool = false; ?inner };
            ?outer
        }""")
        inner, outer = v.holes
        self.assertFalse(inner.direct)
        self.assertEqual([l.binding.type for l in inner.live], ["bool"])
        self.assertEqual([l.binding.type for l in outer.delta], ["Frame"])
        self.assertTrue(outer.direct)

    def test_destinations(self):
        hole, = view("fn f() -> u64 { let b: u8 = ?first; 42 }").holes
        self.assertEqual((hole.expected, hole.live), ("u8", ()))
        hole, = view("fn first(x: bool, y: u8) -> u64 { 3 } fn f() -> u64 { first(true, ?v) }").holes
        self.assertEqual(hole.expected, "u8")
        hole, = view("fn f(n: u64) -> u64 eff [Fuel @<= 5 * n + 1] { return ?slot; }").holes
        self.assertEqual((hole.expected, hole.fuel), ("u64", None))
        self.assertEqual(view("fn f() -> u64 { 3 + ?v }").holes[0].expected, "")

    def test_paths(self):
        v = view(TYPES+"""fn f(sink a: Guard, sink b: Guard) -> u64 {
            consume(sink a);
            acquire()?;
            consume(sink a);
            ?fix
        }""")
        self.assertEqual([tile.kind for tile in v.tiles], ["order", "unwind", "reuse", "hole"])
        self.assertEqual(v.tiles[1].binding, v.lanes[1].binding.span)
        self.assertFalse(v.holes[0].direct)
        self.assertEqual([l.binding.name for l in v.holes[0].delta], ["b"])
        self.assertFalse(view("fn f(x: u64) -> u64 { if x == 1 { 3 } else { ?x } }").holes[0].direct)

    def test_incomplete(self):
        v = view("fn bad(x: u64) -> u64 { x + (")
        self.assertEqual([e.message for e in v.tiles], ["expected }", "expected )"])
        for n in range(len(EXAMPLE)+1):
            m = Module.read(EXAMPLE[:n])
            table = Symbols(m)
            for interval in m.intervals:
                analyze(interval.item, table)

    def test_import(self):
        q = Queries(lambda it, module, deps: analyze(it, Symbols(module, deps)))
        q.publish("types", Module.read(TYPES))
        src = Module.read("fn f(sink a: Frame) -> u64 { ?x }")
        q.publish("client", src, ("types",))
        self.assertEqual(len(q.demand("client", 0).holes[0].delta), 1)
        q.publish("types", Module.read(TYPES.replace("linear struct Frame", "copy struct Frame")))
        self.assertEqual(len(q.demand("client", 0).holes[0].delta), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

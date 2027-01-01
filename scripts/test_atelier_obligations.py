from pathlib import Path
import unittest

from atelier_obligations import obligations
from atelier_revisions import Module, Queries

INC = "pub fn inc(n: u8) -> u8 requires n < 255 ensures result > n { n + 1 }"
LOOP = """fn count(n: u8) -> u8 ensures result == n {
    let mut x: u8 = 0u8;
    while x < n invariant x <= n {
        x = x + 1;
    }
    x
}"""
SIDE = """pub fn inc(n: u8) -> u8 { n +% 1 }
fn ensures_inc(n: u8, result: u8) -> bool { result > n }
fn other() -> u8 { 2 }
"""


def goals(source):
    module = Module.read(source)
    return {g.label: g for g in obligations(module.intervals[0].item, module)}


class Obligations(unittest.TestCase):
    def test_overflow(self):
        answers = goals(INC)
        self.assertEqual(len(answers), 4)
        self.assertTrue(all(a.verdict.status == "proved" for a in answers.values()))
        source = INC.replace("requires n < 255 ", "")
        answers = goals(source)
        goal = answers["result defined"]
        self.assertEqual(goal.span.text(source.encode()), "n + 1")
        self.assertEqual(goal.verdict.bindings, (("n", 255),))
        self.assertEqual(answers["ensures"].verdict.status, "proved")
        source = source.replace("n + 1", "n +% 1")
        answers = goals(source)
        self.assertEqual(answers["ensures"].verdict.bindings, (("n", 255),))
        self.assertEqual(answers["ensures"].span.text(source.encode()), "result > n")
        dead = goals(INC.replace("n < 255", "n != n"))
        self.assertEqual(dead["preconditions reachable"].verdict.status, "unreachable")
        self.assertEqual(dead["ensures"].verdict.status, "unreachable")

    def test_let(self):
        answer = goals(INC.replace("n + 1", "let m: u8 = n + 1; return m;"))
        self.assertEqual(len(answer), 5)
        self.assertTrue(all(g.verdict.status == "proved" for g in answer.values()))

    def test_invariant(self):
        good = goals(LOOP)
        self.assertEqual(len(good), 7)
        self.assertTrue(all(g.verdict.status == "proved" for g in good.values()))
        initial = goals(LOOP.replace("0u8", "1u8"))
        self.assertEqual(initial["invariant entry"].verdict.bindings, (("n", 0),))
        step = goals(LOOP.replace("x + 1", "x + 2"))
        self.assertEqual(step["loop step defined"].verdict.bindings, (("n", 255), ("x", 254)))
        witness = dict(step["invariant preserved"].verdict.bindings)
        self.assertLess(witness["x"], witness["n"])
        self.assertGreater(witness["x"]+2, witness["n"])
        self.assertLessEqual(witness["x"]+2, 255)

    def test_recheck(self):
        q = Queries(obligations)
        module = Module.read(SIDE)
        q.publish("m", module)
        answer = q.demand("m", 0)
        self.assertEqual(answer[-1].verdict.status, "refuted")
        point = SIDE.index("2")
        module = module.edit(point, point+1, "3")
        q.publish("m", module)
        self.assertIs(q.demand("m", 0), answer)
        point = SIDE.index("result >")
        module = module.edit(point, point+len("result > n"), "result == n +% 1")
        q.publish("m", module)
        self.assertEqual(q.demand("m", 0)[-1].verdict.status, "proved")
        self.assertEqual(q.computations, 2)

    def test_repository(self):
        module = Module.read((Path(__file__).resolve().parents[1]/"contracts/policy.ves").read_text())
        item, = (r.item for r in module.intervals if r.item.name == "project")
        answer = obligations(item, module)
        self.assertEqual(answer[-1].label, "ensures_project")
        self.assertEqual(answer[-1].verdict.status, "proved")

    def test_refusal(self):
        for src in (INC.replace("n: u8", "n: u32"), INC.replace("result > n", "result"),
                    INC.replace("n + 1", "danger(n)"), INC.replace("requires", "try_ensures"),
                    LOOP.replace("x = x", "x = y"), SIDE.replace("result: u8", "result: u16"),
                    SIDE+SIDE, LOOP.replace("x + 1", ""), INC.replace("n + 1", "n +")):
            with self.subTest(src=src):
                self.assertEqual(set(goals(src)), {"outside unsigned profile"})
        for i in range(len(LOOP)):
            module = Module.read(LOOP[:i])
            for interval in module.intervals:
                obligations(interval.item, module)


if __name__ == "__main__":
    unittest.main(verbosity=2)

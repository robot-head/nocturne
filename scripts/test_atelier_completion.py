import unittest

from atelier_checker import checker
from atelier_completion import candidates, complete, context
from atelier_rank import Mark, rank
from atelier_revisions import Module
from atelier_scope import Symbols, analyze
from test_atelier_checker import FRAME, GOOD

CONSUME = FRAME.replace("BODY", "?close")


def site(source):
    return Module.read(source), source.encode().index(b"?")


class Static(unittest.TestCase):
    def test_mask(self):
        m, _ = site(CONSUME)
        row = m.intervals[-1].item
        syms = Symbols(m)
        hole, = analyze(row, syms).holes
        ctx = context(hole)
        choices = tuple(candidates(hole, ctx, syms, row.name))
        scores = rank(ctx, [c.proposal for c in choices])
        marks = {c.expression: d.mark for c, d in zip(choices, scores, strict=True)}
        self.assertEqual(marks, {"f": Mark.TypeMismatch, "0": Mark.LinearityUnspent,
                                 "1": Mark.LinearityUnspent, "consume(sink f)": Mark.Consistent})

    def test_conflicts(self):
        source = """linear struct F { n: u64, }
fn pair(sink a: F, sink b: F) -> u64 { 1 }
fn budget(sink a: F) -> u64 eff [Fuel @<= 3] { ?hole }
"""
        m, _ = site(source)
        row, syms = m.intervals[-1].item, Symbols(m)
        hole, = analyze(row, syms).holes
        ctx = context(hole)
        choices = tuple(candidates(hole, ctx, syms, row.name))
        self.assertFalse(choices[-1].proposal.modes_ok)
        self.assertEqual(choices[-1].expression, "pair(sink a, sink a)")
        source = source.replace(", sink b: F", "").replace("u64 { 1 }", "u64 eff [Fuel @<= 5] { 1 }")
        answer = complete(*site(source))
        self.assertFalse(answer.ghosts)
        self.assertIn(("pair(sink a)", "GradeExceeded"), answer.declined)

    def test_no_guess(self):
        for src in ("fn f(x: u64) -> u64 { 1 + ?q }",
                    "fn f(x: u64) -> u64 eff [Fuel @<= x] { ?q }",
                    "fn f(sink x: Foreign) -> u64 { ?q }"):
            with self.assertRaises(ValueError):
                complete(*site(src))
        with self.assertRaises(ValueError):
            complete(Module.read(GOOD), 2)


class Preview(unittest.TestCase):
    def test_ownership(self):
        m, pos = site(CONSUME)
        batch = complete(m, pos+1)
        self.assertEqual([g.text for g in batch.ghosts], ["consume(sink f)"])
        changed = batch.accept(m, 0)
        self.assertEqual(changed.rope.text(), GOOD)
        self.assertTrue(checker().query(changed.rope.text()).clean)
        self.assertEqual(m.rope.text(), CONSUME)
        with self.assertRaises(ValueError):
            batch.accept(m.edit(0, 0, "// changed\n"), 0)
        with self.assertRaises(IndexError):
            batch.accept(m, -1)

    def test_fail_closed(self):
        # A locally consistent answer still has to check in the whole module.
        m, at = site(CONSUME+"\npub fn broken() -> u64 { false }\n")
        batch = complete(m, at)
        self.assertFalse(batch.ghosts)
        self.assertTrue(any(text == "consume(sink f)" for text, _ in batch.declined))

    def test_bool(self):
        m, at = site("pub fn enable(x: bool) -> bool { ?enabled }")
        batch = complete(m, at)
        self.assertEqual({g.text for g in batch.ghosts}, {"x", "true", "false"})
        history = [batch.ghosts[0].event]*10
        self.assertEqual(complete(m, at, history), complete(m, at, history))
        for i, ghost in enumerate(batch.ghosts):
            self.assertTrue(checker().query(batch.accept(m, i).rope.text()).clean)


if __name__ == "__main__":
    unittest.main(verbosity=2)

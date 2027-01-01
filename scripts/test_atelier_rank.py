from dataclasses import replace
import math
import unittest

from atelier_rank import Context, Mark, NEUTRAL, Proposal, rank


class Ranker(unittest.TestCase):
    ctx = Context(42, 0b11, 20, 4096, 7)
    base = Proposal(42, 3, 20, 4096, 7, True, family=1)

    def test_marks(self):
        variants = (self.base, replace(self.base, actual=0), replace(self.base, consumed=5),
                    replace(self.base, stack=4097), replace(self.base, modes_ok=False),
                    replace(self.base, model=8))
        answers = rank(self.ctx, variants)
        self.assertEqual([a.mark for a in answers], list(Mark))
        self.assertAlmostEqual(answers[0].score, math.log(2.0))
        self.assertTrue(all(a.score is None for a in answers[1:]))
        self.assertEqual(rank(self.ctx, (replace(self.base, fuel=21),))[0].mark, Mark.GradeExceeded)
        self.assertEqual(rank(replace(self.ctx, expected=0), (variants[1],))[0].mark, Mark.TypeMismatch)

    def test_preferences(self):
        pair = (self.base, replace(self.base, family=2, features=1))
        x, y = rank(self.ctx, pair, weights=NEUTRAL)
        self.assertEqual(x, y)
        x, y = rank(self.ctx, pair)
        self.assertGreater(y.score, x.score)
        events = (self.ctx.event(1),)*64+(Context(9, 0, 0, 0).event(2),)*64
        ranked = rank(self.ctx, pair, events)
        self.assertGreater(ranked[0].score, ranked[1].score)
        self.assertEqual(rank(self.ctx, pair, events), ranked)
        self.assertEqual(rank(self.ctx, pair), (x, y))

    def test_math(self):
        logits = (-500.0, -1.0, 0.0, 0.5, 8.0, 10.0, 1e27)
        batch = [replace(self.base, logit=x) for x in logits]
        for x, d in zip(logits, rank(self.ctx, batch), strict=True):
            self.assertAlmostEqual(d.score, math.log(1.0+math.exp(min(x, 8.0))), places=12)

    def test_errors(self):
        for p in (replace(self.base, logit=math.nan), replace(self.base, family=64),
                  replace(self.base, features=65536), replace(self.base, fuel=-1)):
            with self.assertRaises(ValueError):
                rank(self.ctx, (self.base, p))
        for count in (0, 65):
            with self.assertRaises(ValueError):
                rank(self.ctx, (self.base,)*count)
        for events in ((0,)*129, (4096,), (-1,)):
            with self.assertRaises(ValueError):
                rank(self.ctx, (self.base,), events)


if __name__ == "__main__":
    unittest.main(verbosity=2)

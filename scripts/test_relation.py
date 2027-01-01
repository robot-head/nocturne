import unittest

from prism_columns import Batch, Layout, MAX
from prism_relation import CliDiag, Pair, plan, relate


def execute(layout, batches, **args):
    return [row for batch in relate(layout, batches, args) for row in batch.rows()]


class Relation(unittest.TestCase):
    fields = Layout(("key", "size", "name"), frozenset({"name"}))
    first = [dict(key=0, size=2, name="zero"), dict(key=MAX, size=5, name="max"),
             dict(key=0, size=7, name="zero")]
    second = [dict(key=MAX, size=MAX, name="max"), dict(key=1, size=0, name="zero")]

    def setUp(self):
        self.batches = [Batch.from_rows(self.fields, b) for b in [self.first, self.second]]

    def test_plan(self):
        for args in (dict(gt=1), dict(field="key"), dict(field="name", lt=2),
                     dict(project="key,key"), dict(project="name,missing"),
                     dict(join="key"), dict(sum="name"), dict(group="missing"),
                     dict(project="name", count=True)):
            with self.assertRaises(CliDiag) as e:
                plan(self.fields, args, 39)
            self.assertEqual((e.exception.at, e.exception.code), (39, "E_SCHEMA"))
        self.assertEqual(execute(self.fields, [], sum="size", count=True), [dict(sum=0, count=0)])

    def test_groups(self):
        self.assertEqual(execute(self.fields, self.batches, group="key", sum="size", count=True),
                         [dict(key=0, sum=9, count=2), dict(key=MAX, sum=MAX, count=2),
                          dict(key=1, sum=0, count=1)])
        self.assertEqual(execute(self.fields, self.batches, group="name", sum="size", count=True),
                         [dict(name="zero", sum=9, count=3), dict(name="max", sum=MAX, count=2)])
        self.assertEqual(execute(self.fields, self.batches, field="key", gt=0, group="name"),
                         [dict(name="max"), dict(name="zero")])
        self.assertEqual(execute(self.fields, self.batches, field="size", gt=2, lt=7,
                                 project="@name,key"), [dict(name="max", key=MAX)])
        self.assertEqual(execute(self.fields, self.batches, sum="size", count=True),
                         [dict(sum=MAX, count=5)])

    def test_many_to_many(self):
        for field in ("name", "key"):
            joined = execute(Pair(self.fields, self.fields), (self.batches, self.batches), join=field)
            rows = self.first+self.second
            reference = [a | {"right_"+k: v for k, v in b.items() if k != field}
                         for a in rows for b in rows if a[field] == b[field]]
            self.assertEqual(joined, reference)
            self.assertEqual(execute(Pair(self.fields, self.fields), (self.batches, []), join=field), [])
            self.assertEqual(execute(Pair(self.fields, self.fields), (self.batches, self.batches),
                                     join=field, count=True), [dict(count=len(reference))])


if __name__ == "__main__":
    unittest.main(verbosity=2)

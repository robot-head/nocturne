from collections import defaultdict
import random
import unittest

from fugue import MAX, RIGHT, traverse


class Sequence(unittest.TestCase):
    def test_order(self):
        rng = random.Random(0x42)
        for n in (0, 1, 2, 3, 7, 25, 87, 113, 315, 1024, 8192):
            children, rows = defaultdict(list), []
            for i in range(1, n+1):
                parent = rng.randrange(i)
                side = 1 if parent == 0 else rng.randrange(2)
                rows.append((i//3, i%3, 1, 0, parent, side, rng.randrange(2)))
                children[parent, side].append(i)
            full, projected = [], []

            def visit(index):
                for child in children[index, 0]:
                    visit(child)
                if index:
                    full.append(index | (RIGHT if children[index, 1] else 0))
                    if rows[index-1][-1]:
                        projected.append(index)
                for child in children[index, 1]:
                    visit(child)

            visit(0)
            self.assertEqual(traverse(rows), (tuple(full), tuple(projected)))

    def test_deep(self):
        for direction in (0, 1):
            records = [(1, 0, 0, i, i, direction if i else 1, 1) for i in range(MAX)]
            _, visible = traverse(records)
            self.assertEqual(visible, tuple(range(1, MAX+1) if direction else range(MAX, 0, -1)))

    def test_rejections(self):
        root = (1, 1, 1, 0, 0, 1, 1)
        for rows in [[root, root], [root, (0, 1, 1, 1, 1, 1, 1)], [root]*(MAX+1)]:
            with self.assertRaises(ValueError):
                traverse(rows)
        for i, v in [(4, 1), (4, 2), (5, 0), (5, 2), (6, 2), (3, -1), (0, 1 << 64)]:
            with self.assertRaises(ValueError):
                traverse([(*root[:i], v, *root[i+1:])])


if __name__ == "__main__":
    unittest.main(verbosity=2)

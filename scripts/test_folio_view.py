import random
import unittest

from folio_view import Row, row_start, shift, visible
from sumtree import SumTree


def layout(text, width):
    start = 0
    for i, line in enumerate(text.split("\n")):
        for j in range(0, max(1, len(line)), width):
            yield Row(i, start+j, line[j:j+width], j > 0, j+width < len(line))
        start += len(line)+1


class Viewport(unittest.TestCase):
    def test_window(self):
        rng = random.Random(578)
        for width in (1, 2, 3, 4, 6, 15, 90):
            for source in ("", "xy", "😺pqr\n\nzzxy\n", "t"*256, "\n\n",
                           "".join(rng.choices("\nabcdef👩", k=600))):
                tree = SumTree.from_text(source)
                view = list(layout(source, width))
                for start in (0, len(source), rng.randrange(len(source)+1)):
                    i, = [k for k, row in enumerate(view) if row.contains(start)]
                    self.assertEqual(row_start(tree, start, width), view[i].start)
                    self.assertEqual(visible(tree, start, width, 9), tuple(view[i:i+9]))
                    for jump in (-20, -1, 0, 1, 20):
                        target = view[max(0, min(len(view)-1, i+jump))]
                        self.assertEqual(shift(tree, start, width, jump), target.start)
                        self.assertTrue(target.contains(shift(tree, start, width, jump, width)))

    def test_long(self):
        # A single logical line too large to flatten into memory.
        tree = SumTree.from_text("🐈"*1024)
        for _ in range(26):
            tree = tree.concat(tree)
        row = visible(tree, len(tree)-1, 20, 5)
        self.assertEqual(len(row), 1)
        self.assertEqual(row[0].end, len(tree))
        self.assertTrue(row[0].continued)
        top = shift(tree, row[0].start, 20, -4)
        self.assertEqual(visible(tree, top, 20, 5)[-1], row[0])
        for width, height in ((512, 4097), (0, 1), (40, 0), (4096, 4096)):
            with self.assertRaises(ValueError):
                visible(tree, 0, width, height)


if __name__ == "__main__":
    unittest.main(verbosity=2)

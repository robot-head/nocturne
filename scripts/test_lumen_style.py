"""Compare both Vesper paths with a scalar reference, including partial tiles."""
import random
import unittest

from lumen_dom import Invalid, Row
from lumen_style import Atom, engine, match, tracks


class Style(unittest.TestCase):
    def test_selector(self):
        rng = random.Random(291)
        names = ("*", "h1", "P", ".a", "h1.active", ".a.b", "#elm", ".a#elm",
                 "h1#elm.a.b", ".unused", ".g", ".g.i")
        atoms = [Atom.parse(name) for name in names]
        self.assertEqual(atoms[-4].score, (1, 2, 1))
        for invalid in ("a.b.c.d", "#a#b", ":hover", ".a:not(p)", "", "!"):
            self.assertIsNone(Atom.parse(invalid))
        for n in (1, 3, 15, 16, 17, 31, 32, 33, 255, 256, 257, 1024, 4095):
            rows = [Row(1, rng.choice(("h1", "p", "article")),
                        (("class", rng.choice(("a b", "active", "a b c d e f g i", "g", ""))),
                         ("id", rng.choice(("", "elm", "i"))))) for _ in range(n)]
            expected = {}
            for atom in atoms:
                expected[atom] = sum(1 << i for i, row in enumerate(rows)
                                     if (not atom.tag or row.tag == atom.tag)
                                     and (not atom.identifier or row.attr("id") == atom.identifier)
                                     and all(c in row.attr("class").split() for c in atom.classes))
            for p in (True, False):
                self.assertEqual(match(rows, atoms, parallel=p), expected)
        self.assertEqual(engine().call("cascade", bytes(1280), 17, bytes(32), bytearray(16)), 0)
        with self.assertRaises(Invalid):
            match([Row(1, "p", (("class", "a b c d e f g h i"),))], atoms)

    def test_tracks(self):
        rng = random.Random(99)
        for _ in range(500):
            n, width, gap = rng.randrange(1, 40), rng.randrange(4096), rng.randrange(12)
            items = [(rng.randrange(50, 128), rng.randrange(1, 8), rng.randrange(40)) for _ in range(n)]
            cols = rng.randrange(1, 30)
            grid = tracks(items, width, gap, cols)
            for i, (x, w) in enumerate(grid):
                self.assertGreaterEqual(w, 0)
                if i % cols:
                    self.assertEqual(x, sum(grid[i-1])+gap)
                else:
                    self.assertEqual(x, 0)
                if i % cols == cols-1:
                    self.assertEqual(x+w, max(width, (cols-1)*gap))
            flex = tracks(items, width, gap)
            for i, (x, w) in enumerate(flex):
                self.assertGreaterEqual(w, items[i][2])
                self.assertEqual(x, sum(flex[i-1])+gap if i else 0)
            self.assertEqual(sum(flex[-1]), max(width, sum(r[2] for r in items)+(n-1)*gap))
        self.assertEqual(tracks([(10, 0, 2)], 100), ((0, 10),))
        for items in ([], [(1, 0, 2)], [(65536, 0, 0)], [(18, -1, 0)]):
            with self.assertRaises(Invalid):
                tracks(items, 1024)


if __name__ == "__main__":
    unittest.main(verbosity=2)

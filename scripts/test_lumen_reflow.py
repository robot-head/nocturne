import unittest

from lumen_dom import Document, Invalid, Row
from lumen_reflow import Boxes


class Geometry(unittest.TestCase):
    def test_atomic(self):
        doc = Document(4, (Row(0, "root"), Row(1, "section"), Row(2, "p")))
        head = doc.head
        cells = Boxes()
        rows = [(0, 0, 500, 900), (0, 0, 100, 100), (5, 5, 90, 90)]
        self.assertEqual(cells.publish(head, rows), 3)
        self.assertEqual(cells.dirty(), (1, 2, 3))
        self.assertEqual(cells.publish(head, rows), 0)
        self.assertEqual(cells.dirty(), ())
        rows[1] = (0, 0, 200, 400)
        bad = rows[:2]+[(1 << 22, 0, 100, 20)]
        with self.assertRaises(Invalid):
            cells.publish(head, bad)
        self.assertEqual(cells.read(head.ref(2)), (0, 0, 100, 100))
        self.assertEqual(cells.dirty(), ())
        self.assertEqual(cells.publish(head, rows), 1)
        self.assertEqual(cells.dirty(), (2,))
        other = Document(4, head.rows)
        with self.assertRaises(Invalid):
            cells.publish(other.head, rows)
        after = doc.splice(head.ref(2), [Row(0, "p")])
        self.assertEqual(cells.publish(after, rows[:2]), 2)
        with self.assertRaises(Invalid):
            cells.read(head.ref(2))
        with self.assertRaises(Invalid):
            cells.publish(head, rows)
        self.assertEqual(cells.read(after.ref(2)), rows[1])


if __name__ == "__main__":
    unittest.main(verbosity=2)

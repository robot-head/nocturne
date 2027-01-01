"""Region isolation and atomic publication at the worker boundary."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import random
from threading import Barrier
import unittest

from lumen_dom import Document, Invalid, MAX_NODES, Row, index, render, ROW

BODY = (Row(0, "body"), Row(1, "p"), Row(2, "#text", text="sky"),
        Row(1, "div"), Row(4, "#text", text="moon"))


class DOM(unittest.TestCase):
    def test_snapshots(self):
        doc = Document(1, BODY)
        old = doc.head
        self.assertEqual([v.slot for v in old.children(old.ref(1))], [2, 4])
        alien = Document(1, BODY)
        with self.assertRaises(Invalid):
            doc.update(alien.head.ref(3), text="foreign")
        head = doc.update(old.ref(3), text="night")
        self.assertEqual(head.text(head.ref(1)), "nightmoon")
        self.assertEqual(old.text(old.ref(1)), "skymoon")
        with self.assertRaises(Invalid):
            doc.update(old.ref(3), text="late")
        with self.assertRaises(Invalid):
            doc.update(head.ref(2), attrs=(("id", "a"), ("id", "b")))
        self.assertIs(doc.head, head)
        head = doc.splice(head.ref(2), (Row(0, "iframe"),))
        self.assertEqual(head.rows[3].parent, 3)
        self.assertEqual(head.links[1].following, 3)
        head = doc.splice(head.ref(2))
        self.assertEqual(head.rows[2].parent, 2)
        self.assertEqual(head.text(head.ref(1)), "moon")
        with self.assertRaises(Invalid):
            doc.splice(head.ref(1))
        doc.close()
        with self.assertRaises(Invalid):
            doc.head
        self.assertEqual(head.text(head.ref(1)), "moon")

    def test_generation_race(self):
        doc = Document(227, BODY)
        barrier = Barrier(4)
        def replace_text(i):
            head = doc.head
            ref = head.ref(3)
            barrier.wait()
            try:
                return doc.update(ref, text=str(i)).generation
            except Invalid:
                return 0
        with ThreadPoolExecutor(4) as group:
            self.assertEqual(sorted(group.map(replace_text, range(4))), [0, 0, 0, 2])
        self.assertEqual(doc.head.generation, 2)

    def test_rejected(self):
        for rows in ((), BODY+(Row(2, "div"),), BODY+(Row(6, "span"),),
                     BODY+(Row(0, "html"),), BODY+(Row(5, "#text"),),
                     BODY+(Row(1, "iframe"), Row(6, "div")),
                     tuple(Row(i, "div") for i in range(65)), (Row(0, "#text"),)):
            with self.assertRaises(Invalid):
                Document(1, rows)
        for payload in (ROW.pack(1, 2, 0, 1), ROW.pack(2, 1, 0, 1), b"short"):
            with self.assertRaises(Invalid):
                render(1, 1, 1, 1, payload, 40)
        self.assertEqual(index(1, 1, [Row(i, "div") for i in range(64)])[-1].depth, 63)

    def test_independent_preorder(self):
        rng = random.Random(1401)
        rows, depths, limits, parents, children = [], [], [], [], {}
        for i in range(MAX_NODES):
            if i:
                while len(parents) > 1 and (rng.random() < 0.55 or len(parents) >= 60):
                    limits[parents.pop()-1] = i
            depths.append(len(parents))
            parent = parents[-1] if parents else 0
            rows.append(Row(parent, "div"))
            children.setdefault(parent, []).append(i+1)
            parents.append(i+1)
            limits.append(MAX_NODES)
        head = Document(10, rows).head
        self.assertEqual([l.depth for l in head.links], depths)
        self.assertEqual([l.end for l in head.links], limits)
        for i, slots in children.items():
            if i:
                self.assertEqual([ref.slot for ref in head.children(head.ref(i))], slots)
                self.assertEqual([head.links[s-1].previous for s in slots], [0]+slots[:-1])
        with self.assertRaises(Invalid):
            head.get(replace(head.ref(1), generation=0))
        with self.assertRaises(Invalid):
            Document(10, rows+[Row(1, "p")])


if __name__ == "__main__":
    unittest.main(verbosity=2)

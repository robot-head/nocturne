from itertools import permutations
import random
import unittest

from blake3 import blake3
from workspace import Event, HEADER, Workspace, RIGHT, DELETE, ROOT, engine


class Graph(unittest.TestCase):
    def test_edges(self):
        doc = Workspace(actor=1)
        doc.replace(0, 0, "αβδ")
        doc.replace(2, 2, "γ")
        doc.replace(0, 0, "🌙 ")
        doc.replace(1, 3, "あ")
        self.assertEqual(doc.text(), "🌙あβγδ")
        doc.replace(0, len(doc), "")
        doc.replace(0, 0, "empty")
        self.assertEqual(doc.text(), "empty")
        self.assertGreater(doc.event_count, len(doc))

    def test_edit_oracle(self):
        r = random.Random(472)
        doc, text = Workspace(), ""
        for i in range(300):
            a = r.randrange(len(text)+1)
            b = r.randrange(a, min(len(text), a+7)+1)
            t = "".join(r.choices("αβγひ🌙AB \t\n", k=r.randrange(7)))
            text = text[:a]+t+text[b:]
            doc.replace(a, b, t)
            self.assertEqual(doc.text(), text, i)
        self.assertEqual(Workspace.decode(doc.encode()).text(), text)

    def test_causal_merge(self):
        origin = Workspace(actor=17)
        origin.replace(0, 0, "<>")
        replicas = [origin.fork(i) for i in (4, 2, 9)]
        for replica, text in zip(replicas, ("moon", "evening", "star"), strict=True):
            replica.replace(1, 1, text)
        self.assertEqual(origin.text(), "<>")
        wires = set()
        for order in permutations(replicas):
            result = origin.fork()
            for peer in order+order:
                result.merge(peer)
            self.assertEqual(result.text(), "<eveningmoonstar>")
            wires.add(result.encode())
        self.assertEqual(len(wires), 1)

    def test_concurrent_children(self):
        doc = Workspace(actor=44)
        doc.replace(0, 0, "axb")
        a, b = doc.fork(1), doc.fork(2)
        a.replace(1, 2, "AAA")
        b.replace(2, 2, "BBB")
        b.replace(1, 2, "")
        a.merge(b)
        b.merge(a)
        self.assertEqual(a.encode(), b.encode())
        self.assertEqual(a.text(), "aAAABBBb")

    def test_delivery_order(self):
        rng = random.Random(58)
        root = Workspace()
        a, b, c, d = peers = [root.fork(i+1) for i in range(4)]
        for _ in range(120):
            r, s = rng.sample(peers, 2)
            if rng.randrange(4) == 1:
                r.merge(s)
            pos = rng.randrange(len(r)+1)
            r.replace(pos, min(len(r), pos+rng.randrange(2)), str(r.actor)*3)
        a.merge(c)
        b.merge(d)
        a.merge(b)
        d.merge(a)
        self.assertEqual(a.encode(), d.encode())
        c.merge(b)
        b.merge(c)
        b.merge(a)
        self.assertEqual(b.text(), a.text())

    def test_conflict(self):
        doc = Workspace(actor=11)
        a, b = doc.fork(3), doc.fork(3)
        a.replace(0, 0, "z")
        b.replace(0, 0, "y")
        for wrong in (b, Workspace(), Workspace(document=doc.document, domain=b"OTHER")):
            with self.assertRaises(ValueError):
                a.merge(wrong)
        self.assertEqual(a.text(), "z")
        doc.merge(a)
        wire = doc.encode()
        for bad in (wire[:-1], wire+b"!", b"x"+wire[1:], wire[:HEADER.size]):
            with self.assertRaises(ValueError):
                Workspace.decode(bad)
        bad = wire[:-32]+b"!"
        with self.assertRaises(ValueError):
            Workspace.decode(bad+blake3(bad).digest())
        for bad in (Event((0, 1), ROOT, RIGHT, b"x"),
                    Event((1, 1), ROOT, 1, b"x"),
                    Event((1, 1), (1, 1), DELETE, b""),
                    Event((1, 1), (0, 1), RIGHT, b"x"),
                    Event((1, 1), ROOT, RIGHT, b"xy")):
            with self.assertRaises(ValueError):
                doc._publish((bad,))
        self.assertEqual(doc.text(), "z")
        self.assertEqual(engine().call("render", b"\0"*8, bytearray(1024), bytearray(24), 0), 0)

    def test_long_spine(self):
        doc = Workspace()
        doc.replace(0, 0, "a"*30000)
        doc.replace(14999, 15001, "🙂")
        self.assertEqual(doc.text(), "a"*14999+"🙂"+"a"*14999)


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""A slow per-character tree is independent of the run-compressed walker."""
from collections import defaultdict
import itertools
import random
import unittest

from event_graph import Dot, Edit, plan, replay
from workspace_doc import Document, decode, encode


def oracle(base, edits):
    graph = plan(base, edits)
    children, erased, letters = defaultdict(list), defaultdict(int), {}

    def walk(past):
        result = []

        def visit(node):
            for edge in (0, 1):
                if node and edge:
                    result.append(node)
                for child in children[node, edge]:
                    if child[0] < 0 or past & (1 << child[0]):
                        visit(child)

        visit(None)
        return result, [v for v in result if not erased[v] & past]

    def append(i, parent, side, text):
        for j, c in enumerate(text):
            node = (i, j)
            letters[node] = c
            children[parent, side].append(node)
            parent, side = node, 1

    append(-1, None, 1, base)
    for i, edit in enumerate(graph.edits):
        mask = graph.ancestors[i]
        full, live = walk(mask)
        if edit.at+edit.erase > len(live):
            raise AssertionError("edit outside view")
        for erased_node in live[edit.at:edit.at+edit.erase]:
            erased[erased_node] |= 1 << i
        prev = live[edit.at-1] if edit.at else None
        if any(j < 0 or mask & (1 << j) for j, _ in children[prev, 1]):
            parent, side = full[full.index(prev)+1 if prev else 0], 0
        else:
            parent, side = prev, 1
        append(i, parent, side, edit.text)
    _, result = walk((1 << len(graph.edits))-1)
    return "".join(letters[node] for node in result)


class Replicas(unittest.TestCase):
    def test_non_interleaving(self):
        for position in (0, 1, 2):
            root = Document("[]", actor=1)
            versions = []
            for actor, suffix in enumerate(("ABC", "xyz", "αβγ"), 2):
                replica = root.fork(actor=actor)
                for j, c in enumerate(suffix):
                    replica.edit(position+j, 0, c)
                versions.append(replica.export())
            expected = "[]"[:position]+"ABCxyzαβγ"+"[]"[position:]
            results = set()
            for delivery in itertools.permutations(versions):
                doc = root.fork()
                for packet in delivery:
                    self.assertTrue(doc.receive(packet))
                    self.assertFalse(doc.receive(packet))
                self.assertEqual(doc.text, expected)
                results.add(doc.export())
            self.assertEqual(len(results), 1)

    def test_splice(self):
        a = Document("ab🌙cdef", actor=1)
        a.edit(2, 1, "ω")
        cut = a.frontier
        b = a.fork(actor=2)
        a.edit(1, 3, "")
        b.edit(2, 0, "🐬")
        a.merge(b)
        b.merge(a)
        self.assertEqual(a.text, "a🐬def")
        self.assertEqual(a.text, b.text)
        self.assertEqual(a.snapshot(cut), "abωcdef")
        self.assertEqual(a.snapshot(()), "ab🌙cdef")
        a.edit(0, len(a.text), "new")
        self.assertEqual(a.text, "new")
        b.receive(a.export())
        self.assertEqual(a.export(), b.export())

    def test_agreement(self):
        a = Document("hello", actor=1)
        b = a.fork(actor=2)
        a.edit(5, 0, "!")
        with self.assertRaises(ValueError):
            a.compact([1, 2], [a.acknowledgement(), b.acknowledgement()])
        b.merge(a)
        prior = a.export()
        agree = [a.acknowledgement(), b.acknowledgement()]
        for subset in ([agree[0]], [agree[0]]*2, []):
            with self.assertRaises(ValueError):
                a.compact([1, 2], subset)
            self.assertEqual(a.export(), prior)
        for doc in (a, b):
            doc.compact([1, 2], agree)
            self.assertEqual((doc.text, doc.epoch, doc.frontier), ("hello!", 1, ()))
            self.assertEqual(doc.export(), Document.restore(doc.export()).export())
            with self.assertRaises(ValueError):
                doc.receive(prior)
        b.edit(0, 1, "H")
        a.merge(b)
        self.assertEqual(a.text, "Hello!")

    def test_replay(self):
        rng = random.Random(293)
        for trial in range(140):
            base = "world🐈"[:trial % 7]
            a = Document(base, actor=1)
            for _ in range(trial % 4):
                a.edit(0, min(1, len(a.text)), "xy")
            peers = [a, a.fork(actor=2), a.fork(actor=3), a.fork(actor=4)]
            for _ in range(rng.randint(6, 45)):
                doc, other = rng.sample(peers, 2)
                if rng.randrange(3) == 0:
                    doc.merge(other)
                at = rng.randint(0, len(doc.text))
                n = rng.randint(0, min(4, len(doc.text)-at))
                text = rng.choice(["", "HI", "!", "foo", "🌖"]) if n else "q"
                doc.edit(at, n, text)
            results = set()
            for doc in peers:
                for other in rng.sample(peers, len(peers)):
                    doc.merge(other)
                packet = doc.export()
                results.add(packet)
                root, edits = decode(packet)
                self.assertEqual(doc.text, oracle(root.text, edits), (trial, edits))
                self.assertEqual(Document.restore(packet).text, doc.text)
            self.assertEqual(len(results), 1)

    def test_reject(self):
        a = Document("same", actor=1)
        a.edit(1, 2, "A")
        fork = Document.restore(a.export(), actor=1)
        a.edit(1, 1, "B")
        fork.edit(1, 1, "C")
        original = a.export()
        root, (one, two) = decode(original)
        for bad in (fork.export(), original[:-1], original+b"!", encode(root, (two,)),
                    encode(root, (two, one)), Document("same").export(),
                    encode(root, (one, Edit(Dot(1, 2), 1, (), 0, 0, "Z"))),
                    encode(root, (one, Edit(Dot(3, 1), 2, (one.dot,), 80, 0, "a")))):
            with self.assertRaises(ValueError):
                a.receive(bad)
            self.assertEqual(a.export(), original)
        for delta in ((-1, 0, "a"), (1, 0, ""), (1, 0, "\ud800"), (100, 0, "b")):
            with self.assertRaises(ValueError):
                a.edit(*delta)
        self.assertEqual(a.export(), original)

    def test_long_runs(self):
        base = "a"*200000
        a = Document(base, actor=1)
        b = a.fork(actor=2)
        a.edit(100, 100000, "left")
        b.edit(110, 0, "right")
        a.merge(b)
        _, elts = decode(a.export())
        graph = plan(base, elts)
        self.assertEqual(replay(base, graph), "a"*100+"leftright"+"a"*99900)


if __name__ == "__main__":
    unittest.main(verbosity=2)

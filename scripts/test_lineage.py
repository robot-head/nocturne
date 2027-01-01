"""Compare the public Vesper capability operations with a parent-link model."""
from dataclasses import dataclass
from itertools import product
import random
from struct import Struct
import unittest

import local_library


MAX = (1 << 64)-1
COMMAND = Struct("<9Q")
RESULT = Struct("<10Q")
ROOT = (7, 0, 1)


def positions(mask):
    return frozenset(i for i in range(64) if mask & (1 << i))


def mask(positions):
    return sum(1 << i for i in set(positions))


@dataclass(frozen=True)
class Node:
    owner: int
    epoch: int
    parent: int | None
    pages: frozenset
    rights: frozenset
    kind: int


class History:
    """No cached ancestry or delegated masks, even across slot reuse."""
    def __init__(self):
        self.nodes = {0: Node(1, 1, None, positions(MAX), positions(7), 1)}
        self.retired = []
        self.serial = 1
        self.commands = bytearray()
        self.expected = bytearray()

    def key(self, slot):
        return 7, slot, self.nodes[slot].epoch

    def ancestors(self, slot):
        current = self.nodes[slot]
        while current.parent is not None:
            yield current.parent
            current = self.nodes[current.parent]

    def spent(self, slot):
        return frozenset().union(*(n.pages for n in self.nodes.values() if n.parent == slot))

    def find(self, key, actor=None):
        region, slot, epoch = key
        node = self.nodes.get(slot)
        if (node and region == 7 and node.epoch == epoch
                and (actor is None or actor == node.owner)):
            return node

    def observe(self, actor, key):
        self.commands.extend(COMMAND.pack(0, actor, *key, 0, 0, 0, 0))
        node = self.find(key, actor)
        if node:
            slot = key[1]
            record = (slot+1, len(self.nodes), node.owner, node.epoch, node.parent or 0,
                      mask(self.ancestors(slot)), mask(node.pages), mask(self.spent(slot)),
                      mask(node.rights), node.kind)
            self.expected.extend(RESULT.pack(*record))
        else:
            self.expected.extend(RESULT.pack(0, len(self.nodes), *([0]*8)))

    def snapshot(self):
        for slot, node in self.nodes.items():
            self.observe(node.owner, self.key(slot))

    def grant(self, actor, key, owner, pages, rights, kind):
        self.commands.extend(COMMAND.pack(1, actor, *key, owner, pages, rights, kind))
        parent = self.find(key, actor)
        frames, permissions = positions(pages), positions(rights)
        shape = kind == 1 or len(frames) == 1 and (
            kind == 2 or kind in (3, 4, 5) and permissions == {0, 1})
        if (parent and parent.kind == 1 and owner and frames and permissions and shape
                and frames <= parent.pages-self.spent(key[1]) and permissions <= parent.rights
                and len(self.nodes) < 64 and self.serial < MAX):
            slot = min(set(range(64))-self.nodes.keys())
            self.serial += 1
            self.nodes[slot] = Node(owner, self.serial, key[1], frames, permissions, kind)
            self.expected.extend(RESULT.pack(slot+1, len(self.nodes), 0, self.serial, *([0]*6)))
            return self.key(slot)
        self.expected.extend(RESULT.pack(0, len(self.nodes), *([0]*8)))

    def revoke(self, actor, key, child_key, free=MAX):
        self.commands.extend(COMMAND.pack(2, actor, *key, *child_key, free))
        child = self.find(child_key)
        ok = bool(child and self.find(key, actor) and child.parent == key[1]
                  and child.pages <= positions(free))
        if ok:
            remove = [i for i in self.nodes if i == child_key[1] or child_key[1] in self.ancestors(i)]
            for slot in remove:
                self.retired.append((self.nodes[slot].owner, self.key(slot)))
                del self.nodes[slot]
        self.expected.extend(RESULT.pack(int(ok), len(self.nodes), *([0]*8)))
        return ok


class Agreement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = local_library.load("tests/lineage", "lineage",
                                     {"replay": ("words", "word_buffer")}, ("nucleus",))

    def compare(self, trace):
        raw = bytes(trace.commands)
        out = bytearray(b"\xa5"*len(trace.expected))
        count = len(raw)//COMMAND.size
        self.assertEqual(self.lib.call("replay", raw, out), count)
        if out != trace.expected:
            for i, (expected, found) in enumerate(zip(RESULT.iter_unpack(trace.expected),
                                                       RESULT.iter_unpack(out))):
                command = COMMAND.unpack_from(raw, i*COMMAND.size)
                self.assertEqual(found, expected, f"at operation {i}: {command}")

    def test_domains(self):
        for kind in (0, 1, 2, 3, 4, 5, 6, 255):
            h = History()
            for rights, pages in product(range(256), (0, 1, 1 << 63, 3, MAX)):
                key = h.grant(1, ROOT, MAX, pages, rights, kind)
                h.snapshot()
                if key:
                    h.observe(0, key)
                    h.revoke(1, ROOT, key)
                    h.observe(MAX, key)
            with self.subTest(kind=kind):
                self.compare(h)

    def test_depth_and_reuse(self):
        h = History()
        chain = [ROOT]
        for i in range(63):
            chain.append(h.grant(i+1, chain[-1], i+2, MAX, 7, 1))
            h.snapshot()
        self.assertEqual(chain[-1], (7, 63, 64))
        self.assertIsNone(h.grant(64, chain[-1], 65, 1, 1, 2))
        self.assertFalse(h.revoke(1, ROOT, chain[63]))
        self.assertFalse(h.revoke(2, chain[1], chain[2], MAX-1))
        h.snapshot()
        self.assertTrue(h.revoke(1, ROOT, chain[1]))
        first = h.grant(1, ROOT, 2, 1, 3, 2)
        second = h.grant(1, ROOT, 3, 6, 3, 1)
        self.assertTrue(h.revoke(1, ROOT, first))
        third = h.grant(3, second, 2, 6, 1, 1)
        self.assertLess(third[1], second[1])
        h.grant(2, third, 4, 4, 1, 2)
        for owner, key in h.retired:
            h.observe(owner, key)
            h.grant(owner, key, 4, 1, 1, 1)
        h.snapshot()
        self.assertTrue(h.revoke(1, ROOT, second, 6))
        h.snapshot()
        self.compare(h)

    def test_foreign_and_stale(self):
        h = History()
        branch = h.grant(1, ROOT, 2, 1, 3, 1)
        for region, slot, epoch in product((0, 7, 8, MAX), (0, 1, 2, 64, 65, MAX), (0, 1, 2, MAX)):
            key = region, slot, epoch
            if key in (ROOT, branch):
                continue
            h.observe(1, key)
            h.observe(2, key)
            h.grant(1, key, 4, 2, 1, 2)
            h.revoke(1, key, branch)
            h.revoke(1, ROOT, key)
            h.snapshot()
        self.compare(h)

    def test_histories(self):
        rng = random.Random(0x4e434431)
        for sample in range(12):
            h = History()
            for i in range(384):
                slot = rng.choice(list(h.nodes))
                node = h.nodes[slot]
                if slot and rng.randrange(4) == 0:
                    parent = node.parent
                    free = rng.choice([MAX, mask(node.pages), rng.getrandbits(64)])
                    h.revoke(h.nodes[parent].owner, h.key(parent), h.key(slot), free)
                else:
                    free = sorted(node.pages - h.spent(slot))
                    size = rng.choice((1, 1, 2, len(free)))
                    pages = mask(rng.sample(free, min(size, len(free))))
                    kind = rng.choice((1, 1, 2, 3, 4, 5))
                    h.grant(rng.choice((node.owner, node.owner, 0, 7)), h.key(slot),
                            rng.randrange(9), pages or 1, rng.choice([1, 3, 7, mask(node.rights)]), kind)
                if h.retired:
                    h.observe(*rng.choice(h.retired))
                h.snapshot()
            with self.subTest(sample=sample):
                self.compare(h)

    def test_sizes(self):
        raw = COMMAND.pack(0, 1, *ROOT, 0, 0, 0, 0)
        for source, size in ((b"", 0), (raw[:-8], RESULT.size), (raw, RESULT.size+8),
                             (raw*32769, RESULT.size*32769)):
            dst = bytearray(size)
            self.assertEqual(self.lib.call("replay", source, dst), 0)
            self.assertFalse(any(dst))


if __name__ == "__main__":
    unittest.main(verbosity=2)

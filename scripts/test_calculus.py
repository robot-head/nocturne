"""Cross-check actual proof-backed admission with the allocation-free Vesper scan."""
import random
import unittest

from calculus import (MASK, MAX_KEY, MAX_VERSION, Package, Requirement, lean_batch,
                      native, resolve, words)


class Calculus(unittest.TestCase):
    def test_decisions(self):
        cases, expected = [], []

        def case(policy, graph, verdict):
            cases.append((policy, graph))
            expected.append(verdict)

        edge = Requirement(2, 42, 43, 3)
        good = [Package(2, 42, 1), Package(0, 51, 3, (edge,)),
                Package(1, 60, 7, (Requirement(0, 50, 52, 3), edge))]
        graph = words(good)
        case(7, graph, 2)
        case(3, graph, 0)
        case(MASK, graph+[0], 0)
        case(MASK, words([Package(0, MAX_VERSION, MASK)]), 0)
        case(MASK, words([Package(0, MAX_VERSION-1, MASK)]), 1)
        case(MASK, [0], 0)
        case(MASK, [MAX_KEY+1], 0)
        case(7, words([*good, good[1]]), 0)
        for i in range(1, len(graph)):
            case(7, graph[:i], 0)
        for index, invalid in [(1, 4), (2, 43), (3, 2**32), (9, 1), (10, 43), (11, 42),
                               (12, 5), (12, 0), (13, 0), (16, 65537), (17, 2)]:
            altered = list(graph)
            altered[index] = invalid
            case(7, altered, 0)

        rng = random.Random(42)
        for _ in range(48):
            n = rng.randint(2, 64)
            order = rng.sample(range(n), n)
            packages = []
            for i, k in enumerate(order):
                deps = [] if not i else [i-1] + rng.sample(range(i-1), min(i-1, 3))
                mask = (1 << (i+1))-1
                packages.append(Package(k, i, mask, tuple(
                    Requirement(order[j], j, j+1, (1 << (j+1))-1) for j in deps)))
            case(MASK, words(packages), order[-1]+1)
            p = packages[-1]
            packages[-1] = Package(p.key, p.version, 0, p.dependencies)
            case(MASK, words(packages), 0)
        # A deep closure needs no recursive graph walk.
        chain = [Package(0, 1, 1)] + [Package(i, 1, 1, (Requirement(i-1, 1, 2, 1),))
                                          for i in range(1, MAX_KEY)]
        case(1, words(chain), MAX_KEY)
        self.assertEqual([native(*x) for x in cases], expected)
        self.assertEqual(lean_batch(cases), expected)

    def test_api(self):
        self.assertEqual(resolve(1, [Package(0, 0, 0)]), 0)
        for failed in [[], [Package(1, 0, 0)], [Package(0, 0, 1)],
                       [Package(0, 0, 0), Package(1, 0, 0)]]:
            with self.assertRaises(ValueError):
                resolve(0, failed)


if __name__ == "__main__":
    unittest.main(verbosity=2)

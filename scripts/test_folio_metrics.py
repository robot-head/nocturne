import random
import unittest

from folio_metrics import BYTES, SCALAR, UTF16, LINES, LEAF, Summary, ZERO, leaf, branch, changed, offset


def reference(text, clock=0):
    def units(s):
        return len(s.encode("utf-16-le"))//2
    tail = text.rsplit("\n", 1)[-1]
    level = low = 0
    for c in text:
        level += int(c in "([{")-int(c in ")]}")
        low = min(low, level)
    return Summary(len(text.encode()), len(text), units(text), text.count("\n"), len(tail),
                   units(tail), level, low, clock)


class Metrics(unittest.TestCase):
    def test_monoid(self):
        rng = random.Random(0x440)
        source = "()[]{}a \né\x00☽💫अ👩\u200d💻\r"
        for _ in range(300):
            data = ["".join(rng.choices(source, k=rng.randrange(220))) for _ in range(3)]
            rows = [leaf(s.encode(), k+1) for k, s in enumerate(data)]
            a, b, c = rows
            actual = branch(rows)
            self.assertEqual(actual, reference("".join(data), 3))
            self.assertEqual(actual, branch([branch([a, b]), c]))
            self.assertEqual(actual, branch([a, branch([b, c])]))
            self.assertEqual(actual, branch([ZERO, actual, ZERO]))

    def test_propagation(self):
        rows = [leaf(("}"+"π\n("*i).encode(), i) for i in range(16)]
        next_row = leaf("🌟[]".encode(), 40)
        for n in range(2, 17):
            for i in range(n):
                self.assertEqual(changed(rows[:n], i, next_row),
                                 branch(rows[:i]+[next_row]+rows[i+1:n]))
        for size, at, row in ((1, 0, next_row), (2, 2, next_row), (16, 15, ZERO)):
            with self.assertRaises(ValueError):
                changed(rows[:size], at, row)

    def test_byte_rules(self):
        for data in (b"\xf0\x9f", b"\xc0\x80", b"\xff", b"\x80", b"\xed\xa0\x80",
                     b"\xe0\x80\x81", b"\xf4\x90\x80\x80", b"\xf5\x80\x80\x80",
                     b"\xf0\x80\x80\x80", b"a"*(LEAF+1)):
            with self.assertRaises(ValueError):
                leaf(data)
        self.assertEqual(leaf(b"a"*LEAF).size, LEAF)
        self.assertEqual(leaf("𐀀\U0010ffff".encode()).units, 4)
        for rows in ([], [ZERO]*17, [ZERO._replace(chars=2)], [ZERO._replace(trough=1)]):
            with self.assertRaises(ValueError):
                branch(rows)

    def test_points(self):
        text = "🌒π\r\n🍂🙂\n🌞w\0"
        data = text.encode()
        for index in range(len(text)+1):
            prefix = text[:index]
            size = len(prefix.encode())
            self.assertEqual(offset(data, SCALAR, index), size)
            self.assertEqual(offset(data, BYTES, size), size)
            self.assertEqual(offset(data, UTF16, reference(prefix).units), size)
            if not prefix or prefix.endswith("\n"):
                self.assertEqual(offset(data, LINES, prefix.count("\n")), size)
        for mode, point in ((UTF16, 1), (BYTES, 1), (BYTES, 2), (LINES, 3)):
            with self.assertRaises(ValueError):
                offset(data, mode, point)


if __name__ == "__main__":
    unittest.main(verbosity=2)

from struct import pack
import unittest

from atelier_sundance import Circuit, Unsupported, engine


class Solver(unittest.TestCase):
    def test_boundaries(self):
        for width in (8, 16, 32, 64):
            for symbol, witness in (("+", (1 << width)-1), ("-", 0)):
                query = Circuit(width, ("x",))
                outcome = query.check(query.defined(query.expression(("x", symbol, "1"))))
                self.assertEqual((outcome.status, outcome.bindings), ("refuted", (("x", witness),)))
                self.assertLessEqual(outcome.gates, 65536)
                query = Circuit(width, ("x",))
                query.assume(query.expression(("x", "!=", str(witness))))
                outcome = query.check(query.defined(query.expression(("x", symbol, "1"))))
                self.assertEqual((outcome.status, outcome.bindings), ("proved", ()))

    def test_short_circuit(self):
        query = Circuit(8, ("x",))
        test = query.expression("x == 255 || x + 1 > x".split())
        self.assertEqual(query.check(test).status, "proved")
        query = Circuit(8, ("x",))
        test = query.expression("x + 1 > x || x == 255".split())
        self.assertEqual(query.check(test).bindings, (("x", 255),))
        query = Circuit(8, ("x",))
        test = query.expression("x +% 1 > x || x == 255".split())
        self.assertEqual(query.check(test).status, "proved")

    def test_models(self):
        query = Circuit(8, ("x",))
        goal = query.expression("f ( x ) == f ( x +% 0 )".split(), functions=("f",))
        self.assertEqual(query.check(goal).status, "proved")
        query = Circuit(8, ("x",))
        goal = query.expression("f ( x ) == g ( x )".split(), functions=("f", "g"))
        outcome = query.check(goal)
        self.assertEqual(outcome.status, "refuted")
        self.assertNotEqual(outcome.bindings[1][1], outcome.bindings[2][1])
        query = Circuit(8, ("x",))
        goal = query.expression("f ( x ) == f ( x )".split(), functions=("f",))
        self.assertFalse(query._witness((7, 1, 2)))

    def test_shared_operand(self):
        for op in ("&", "|"):
            for text in (f"( x {op} y ) {op} y == ( x {op} y )",
                         f"x {op} ( x {op} y ) == ( x {op} y )"):
                q = Circuit(64, ("x", "y"))
                self.assertEqual(q.check(q.expression(text.split())).status, "proved")
            q = Circuit(8, ("x", "y"))
            goal = q.expression(f"( ( x + 1 ) {op} y ) {op} y".split())
            self.assertEqual(q.check(q.defined(goal)).bindings[0], ("x", 255))
            q = Circuit(8, ("x", "y", "z"))
            goal = q.expression(f"( x {op} y ) {op} z == ( x {op} y )".split())
            self.assertEqual(q.check(goal).status, "refuted")

    def test_unreachable(self):
        query = Circuit(8, ("x",))
        query.assume(query.expression("x != x".split()))
        self.assertEqual(query.check(query.expression(("false",))).status, "unreachable")
        query = Circuit(8, ())
        self.assertEqual(query.check(query.expression(("true",))).status, "proved")
        query = Circuit(8, ())
        self.assertEqual(query.check(query.expression(("false",))).status, "refuted")

    def test_exhaustive_byte_goals(self):
        for text in ("x / 0 == 42", "true || x % 0 == 0", "x / ( 1 - 1 ) == 1",
                     "x / x == 1", "x == 0 || x / x == 1", "x % 9 < 9", "x * 5 >= x", "x / 5 <= x",
                     "x & 63 == x % 64", "x | 0 == x", "x ^ x == 0", "x *% 0 == 0",
                     "x < 128 || x - 128 < 128", "! ( x == 0 ) || x == 0",
                     "x != 0 && 255 / x >= 1", "x +% 1 -% 1 == x"):
            with self.subTest(text=text):
                q = Circuit(8, ("x",))
                goal = q.expression(text.split())
                expected = "refuted" if any(q._witness((x,)) for x in range(256)) else "proved"
                self.assertEqual(q.check(goal).status, expected)

    def test_refusal(self):
        for text in ("x ++ y", "1u64", "x > 256", "f ( x )", "( x", "! x", "true + x",
                     "x < y < x", "x + = 2", "x +", "0x_", "0b_", "0__1", "1_", "1 " + "+ 1 "*130):
            with self.subTest(text=text), self.assertRaises(Unsupported):
                Circuit(8, ("x", "y")).expression(text.split())
        with self.assertRaises(Unsupported):
            Circuit(64, tuple("abcdefghi"))
        for rows in ((0, 0, 0), (0, 0, 0, 4, 0, 1), (0, 0, 0, 25, 0, 21),
                     (0, 0, 0, 21, 0, 0), (0, 0, 0, 78, 0, 0), (0, 0, 0)*130):
            data = pack(f"<{len(rows)}Q", *rows)
            self.assertEqual(engine().call("solve", data, 8, bytearray(16)), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

import unittest

from atelier_front import MAX_SOURCE, Span, boundary, decode, highlights, parse, table


class Frontend(unittest.TestCase):
    def test_exact_source(self):
        text = ('// αλφα\npub fn solve(n: u64) -> u64 { n +% 2 }\n'
                'fn inner() -> u64 { 7 }\n').encode()
        view = parse(text)
        self.assertEqual(view.diagnostics, ())
        self.assertEqual(view.nodes[0].kind, 200)
        self.assertEqual([d.name.text(text) for d in view.declarations], ["solve", "inner"])
        first = view.declarations[0]
        self.assertEqual((first.kind, first.status), ("fn", 0))
        self.assertIn("pub fn solve", first.header.text(text))
        self.assertEqual(first.body.text(text), "{ n +% 2 }")
        self.assertEqual(first.green, first.body)
        self.assertEqual("".join(a.span.text(text) for a in view.paint), text.decode())
        self.assertEqual("".join(a.span.text(text) for a in view.leaves), text.decode())
        self.assertIn("comment", {a.style for a in view.paint})
        self.assertIn("literal", {a.style for a in view.paint})
        self.assertIn("solve", {a.span.text(text) for a in view.significant()})
        self.assertEqual(parse(text).declarations, parse(text, decorate=False).declarations)
        self.assertFalse(boundary(text, 4))
        self.assertTrue(boundary(text, 5))

    def test_recovery(self):
        text = b"pub fn q(z: u64) -> u64 { z + }\npub fn ok() -> u64 { 42 }"
        row = parse(text)
        self.assertTrue(row.diagnostics)
        self.assertTrue(row.sites)
        self.assertNotEqual(row.declarations[0].status, 0)
        self.assertEqual(row.declarations[-1].name.text(text), "ok")
        self.assertEqual(row.declarations[-1].status, 0)
        self.assertIn(0, {a.owner for a in row.sites})
        self.assertIn(200, {a.kind for a in parse("").nodes})
        for i in range(len(text)+1):
            edit = parse(text[:i])
            self.assertEqual(edit.source, text[:i])
            self.assertTrue(edit.nodes)

    def test_limits(self):
        self.assertEqual(parse(b"x"*(MAX_SOURCE+1)).refusal, 10)
        with self.assertRaises(UnicodeDecodeError):
            parse(b"\x80")
        with self.assertRaises(TypeError):
            parse(bytearray(b"x"))
        source = b"pub fn ok() -> u64 { 42 }"
        rows = tuple(table("analyze", source))
        for bad in ((), (4, 3), (0, 1 << 62, 0, 0, 0, 0), rows[:-1], rows+(0,),
                    rows[:7]+(len(source)+1,)+rows[8:]):
            with self.assertRaises(ValueError):
                decode(source, bad)
        for words in ((1,), (0,), (2, 2), (18 << 32 | 2,), (3,)):
            with self.assertRaises(ValueError):
                tuple(highlights("α".encode(), words))
        self.assertEqual(Span(1, 2).shift(3), Span(4, 5))


if __name__ == "__main__":
    unittest.main(verbosity=2)

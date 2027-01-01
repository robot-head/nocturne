from struct import pack
import unittest

from atelier_checker import MAX_INPUT, Span, checker, decode

FRAME = """// Éditeur
pub linear struct Frame { pub index: u64, }
pub fn consume(sink a: Frame) -> u64 {
    let Frame { index } = a;
    index
}
pub fn use_frame(sink f: Frame) -> u64 { BODY }
"""
GOOD = FRAME.replace("BODY", "consume(sink f)")


def text(s):
    return word(len(s))+s


def word(n):
    return pack("<Q", n)


class Wire(unittest.TestCase):
    def test_fields(self):
        src = "α+".encode()
        start = b"F"+word(1)+text(b"E0402")+text(b"unknown")
        loc = word(2)+word(3)
        end = word(1)+word(0)+word(2)+text(b"live")+word(1)+text(b"sink")
        packet = start+loc+end
        row, = decode(packet, src).findings
        self.assertEqual((row.code, row.span, row.help), ("E0402", Span(2, 3), "sink"))
        self.assertEqual(row.related[0].span.text(src), "α")
        for pos in range(len(packet)):
            with self.assertRaises(ValueError):
                decode(packet[:pos], src)
        for wrong in (b"F"+word(2**64-1), b"T"+word(0), packet+b"!", b"F"+word(0)+b"\0",
                      start+word(1)+word(3)+end, start+word(3)+word(2)+end,
                      start+word(2)+word(4)+end, start+loc+word(0)+word(2)):
            with self.assertRaises(ValueError):
                decode(wrong, src)
        self.assertFalse(decode(b"X", src).clean)
        self.assertEqual(decode(b"Xregion", src).refusal, "region")
        self.assertTrue(decode(b"F"+word(0), src).clean)


class Semantics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = checker()

    def test_ownership(self):
        valid = self.service.query(GOOD)
        self.assertTrue(valid.clean, valid)
        for expected, body in (("E0302", "3"), ("E0303", "consume(sink f) +% consume(sink f)")):
            source = FRAME.replace("BODY", body)
            answer = self.service.query(source)
            self.assertIn(expected, {row.code for row in answer.findings}, answer)
            for row in answer.findings:
                self.assertTrue(row.message)
                selected = row.span.text(source.encode())
                if row.code == "E0302":
                    self.assertEqual(selected, "{ 3 }")
                    self.assertIn("sink f", row.related[0].span.text(source.encode()))
                elif row.code == "E0303":
                    self.assertIn("f", selected)
            self.assertEqual(answer, self.service.query(source.encode()))

    def test_limits(self):
        for data in (b"x"*(MAX_INPUT+1), b"\xff", "pub fn bad() -> u64 { false }",
                     "pub fn open(x: u64) -> u64 { x + }"):
            with self.subTest(sample=data[:48]):
                answer = self.service.query(data)
                self.assertFalse(answer.clean)
        with self.assertRaises(TypeError):
            self.service.query(bytearray())
        self.assertFalse(self.service.query(GOOD, fuel=1).clean)
        self.assertTrue(self.service.query(GOOD).clean)


if __name__ == "__main__":
    unittest.main(verbosity=2)

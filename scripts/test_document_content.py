import random
import unittest

from document_content import marked, same
from workspace_doc import Document


class LogicalContent(unittest.TestCase):
    def test_frontier(self):
        a = Document("🌙\0")
        b = Document("🌙")
        self.assertFalse(a.same_text(b))
        b.edit(1, 0, "\0")
        self.assertTrue(a.same_text(b))
        self.assertNotEqual(a.frontier, b.frontier)
        with self.assertRaises(ValueError):
            a.merge(b)

    def test_marks(self):
        rng = random.Random(0xAF)
        for size in range(0, 1024, 7):
            text = rng.randbytes(size)
            marks = rng.randbytes(size)
            copy = bytes(bytearray(text))
            self.assertTrue(same(text, copy))
            self.assertTrue(marked(text, copy, marks, bytes(bytearray(marks))))
            self.assertTrue(marked(text, copy, bytes(size)))
            self.assertFalse(marked(text, copy, marks+b"0", marks+b"0"))
            self.assertFalse(same(text, copy+b"\0"))
            if size:
                at = rng.randrange(size)
                new = marks[:at]+bytes((marks[at]^1,))+marks[at+1:]
                self.assertFalse(marked(text, copy, new, marks))
                self.assertFalse(same(marks, new))


if __name__ == "__main__":
    unittest.main(verbosity=2)

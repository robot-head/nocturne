import random
import unittest

from folio_metrics import BYTES, SCALAR, UTF16, LINES, WIDTH, LEAF
from sumtree import SumTree
from test_folio_metrics import reference


def leaves(root):
    if root is None:
        return
    if root.height:
        assert 2 <= len(root.children) <= WIDTH
        for child in root.children:
            assert child.height+1 == root.height
            yield from leaves(child)
    else:
        assert 1 <= len(root.data) <= LEAF
        yield root


class Rope(unittest.TestCase):
    def test_chunks(self):
        source = "A"*(LEAF-1)+"👩‍💻\r\nxy☽"
        for chunk in (1, 7, 4095, 4096, 4097, 98765):
            text = (source*4).encode()
            rope = SumTree.from_chunks(text[i:i+chunk] for i in range(0, len(text), chunk))
            self.assertEqual(rope.text(), source*4)
            self.assertEqual(rope.summary, reference(source*4))
            self.assertEqual(len(list(leaves(rope.root))), 5)
        for blocks in ((b"\xc2",), (b"\xf0", b"\x80\x80\x80"), (b"\x80"*(LEAF+1),)):
            with self.assertRaises(ValueError):
                SumTree.from_chunks(blocks)

    def test_coordinates(self):
        text = "🌓\n🥨բ\x00β\r\n𝅘𝅥𝅮[]\n🇧🇷\n"*301
        rope = SumTree.from_text(text)
        for i in [0, 1, 2, 8, len(text)-1, len(text), *range(1, len(text), 103)]:
            pos = rope.position(i)
            metrics = reference(text[:i])
            self.assertEqual(tuple(vars_for_pos(pos)), tuple(metrics[:6]))
            self.assertEqual(rope.position(pos.utf16, UTF16), pos)
            self.assertEqual(rope.position(pos.byte, BYTES), pos)
            self.assertEqual(rope.at(pos.line, pos.column), pos)
            self.assertEqual(rope.at(pos.line, pos.column16, utf16=True), pos)
        for i in (0, 1, 5, 13, 401, 700, 801, 1203, 1204):
            self.assertEqual(rope.line(i), text.split("\n")[i])
        for mode, index in ((UTF16, 1), (BYTES, 3), (SCALAR, len(text)+1), (LINES, 1600)):
            with self.assertRaises((IndexError, ValueError)):
                rope.position(index, mode)
        with self.assertRaises(IndexError):
            rope.at(0, 2)

    def test_local_path(self):
        source = "x"*(301*LEAF)
        tree = SumTree.from_text(source)
        before = {id(leaf) for leaf in leaves(tree.root)}
        updated = tree.splice(109*LEAF+5, 6, "π")
        after = {id(leaf) for leaf in leaves(updated.root)}
        self.assertEqual(len(before-after), 1)
        self.assertEqual(updated.text(), source[:109*LEAF+5]+"π"+source[109*LEAF+11:])
        self.assertEqual(updated.summary.clock, 1)
        self.assertEqual(updated.summary.size, len(source)-4)

    def test_persistence(self):
        source = "x"*(301*LEAF)
        tree = SumTree.from_text(source)
        root = tree.root
        before = {id(leaf) for leaf in leaves(root)}
        updated = tree.splice(109*LEAF+5, 1, "π")
        after = {id(leaf) for leaf in leaves(updated.root)}
        self.assertGreaterEqual(len(before & after), len(before)-4)
        self.assertEqual(tree.text(), source)
        self.assertEqual(updated.text(109*LEAF+4, 109*LEAF+7), "xπx")
        self.assertIs(tree.root, root)
        self.assertEqual(updated.summary.size, len(source)+1)
        self.assertEqual(updated.summary.clock, 1)

    def test_gigabyte_offsets(self):
        # Structurally shared, logically distinct leaves. Exercise offsets
        # past 2^32 without allocating gigabytes of duplicated input.
        unit = SumTree.from_text("a"*(LEAF-1)+"\n")
        tree = unit
        for _ in range(21):
            tree = tree.concat(tree)
        self.assertEqual(len(tree), 1 << 33)
        edited = tree.splice((1 << 32)+5, 1, "🌒")
        self.assertEqual(edited.summary.size, (1 << 33)+3)
        self.assertEqual(edited.at(1 << 20, 6).byte, (1 << 32)+9)
        self.assertEqual(edited.text((1 << 32)+3, (1 << 32)+8), "aa🌒aa")
        self.assertEqual(tree.position(1 << 33).line, 1 << 21)
        self.assertLess(edited.root.height, 22)

    def test_splice(self):
        rng = random.Random(23993)
        alphabet = "👩‍💻πéa🍀{}[]\n"
        text = "".join(rng.choices(alphabet, k=10000))
        rope = SumTree.from_text(text)
        saved = []
        for i in range(320):
            if i % 31 == 0:
                saved.append((text, rope))
            at = rng.randint(0, len(text))
            erase = rng.randint(0, min(len(text)-at, 300 if i % 6 else 1000))
            insert = "".join(rng.choices(alphabet, k=rng.randrange(410)))
            new = rope.splice(at, erase, insert)
            text = text[:at]+insert+text[at+erase:]
            rope = new
            if i % 7 == 0:
                self.assertEqual(rope.text(), text)
                self.assertEqual(rope.summary, reference(text, i+1))
                self.assertEqual(sum(p.summary.chars for p in leaves(rope.root)), len(text))
        for content, old in saved:
            self.assertEqual(old.text(), content)
        self.assertEqual(rope.splice(0, len(text), "").text(), "")

    def test_multi_cursor(self):
        original = SumTree.from_text("abcd", clock=7)
        result = original.replace_many([(2, 0, "x"), (0, 1, "π"), (4, 0, "🐈")])
        self.assertEqual((result.text(), result.clock), ("πbxcd🐈", 8))
        for edits in ([(1, 2, ""), (2, 0, "X")], [(1, 1, ""), (1, 0, "Y")]):
            with self.assertRaises(ValueError):
                original.replace_many(edits)
        self.assertEqual(original.text(), "abcd")
        with self.assertRaises(ValueError):
            original.splice(0, 0, "bad", tick=1)
        empty = SumTree()
        self.assertEqual(empty.splice(0, 0, "a").line(0), "a")
        self.assertEqual(empty.line(0), "")


def vars_for_pos(p):
    return p.byte, p.scalar, p.utf16, p.line, p.column, p.column16


if __name__ == "__main__":
    unittest.main(verbosity=2)

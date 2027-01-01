from pathlib import Path
from tempfile import TemporaryDirectory
import errno
import random
import unittest

from folio import Editor, Selection
from oxbow import Volume, format_volume
from wallet import RO, RW, Wallet
from workspace_doc import Document


class Editing(unittest.TestCase):
    def test_motion(self):
        e = Editor(Document("abcdef\n\nz\n123456\n"))
        self.assertFalse(e.erase())
        e.move("end", 8)
        self.assertEqual(e.point, 6)
        for action, target in (("down", 7), ("down", 9), ("down", 16), ("up", 9)):
            e.move(action, 8)
            self.assertEqual(e.point, target)
        e.move("first", 8, extend=True)
        self.assertEqual(e.selected(), "abcdef\n\nz")
        e.move("right", 8)
        self.assertEqual(e.choices, (Selection(9, 9),))
        e.move("last", 8)
        self.assertFalse(e.erase(backward=False))
        self.assertEqual(e.rows(4, 2, reveal=True)[-1].number, 4)
        e.scroll(-99, 4)
        self.assertEqual(e.rows(4, 4)[0].text, "abcd")

    def test_multicursor(self):
        e = Editor(Document("one\ntwo\nthree\n"))
        e.select(0, 3)
        e.select(8, 13, add=True)
        self.assertEqual(e.selected(), "one\nthree")
        self.assertTrue(e.insert("🌙"))
        self.assertEqual(e.tree.text(), "🌙\ntwo\n🌙\n")
        self.assertEqual(e.choices, (Selection(1, 1), Selection(7, 7)))
        self.assertTrue(e.dirty)
        e.insert("🌒")
        e.erase()
        e.erase()
        self.assertEqual(e.tree.text(), "\ntwo\n\n")
        for _ in range(4):
            self.assertTrue(e.undo())
        self.assertFalse(e.undo())
        self.assertFalse(e.dirty)
        self.assertEqual(e.tree.text(), "one\ntwo\nthree\n")
        for _ in range(4):
            self.assertTrue(e.undo(redo=True))
        self.assertEqual(e.tree.text(), "\ntwo\n\n")
        e.undo()
        e.select(0, 5)
        e.select(3, 6, add=True)
        self.assertEqual(len(e.choices), 1)
        e.insert("new")
        self.assertFalse(e.undo(redo=True))

    def test_random_undo(self):
        rng = random.Random(5901)
        e = Editor(Document("🌗\nhello"*8))
        history = [e.tree.text()]
        for _ in range(200):
            for j in range(rng.randrange(1, 7)):
                start = rng.randrange(len(e.tree)+1)
                e.select(start, min(len(e.tree), start+rng.randrange(6)), add=j != 0)
            text = rng.choice(["", "👩‍💻", "ABC", "x", "\n", "abcde"])
            expected = history[-1]
            for s in reversed(e.choices):
                expected = expected[:s.start]+text+expected[s.end:]
            if e.insert(text):
                history.append(expected)
            self.assertEqual(e.tree.text(), expected)
        for value in reversed(history[:-1]):
            self.assertTrue(e.undo())
            self.assertEqual(e.tree.text(), value)
        for value in history[1:]:
            self.assertTrue(e.undo(redo=True))
            self.assertEqual(e.tree.text(), value)
        self.assertEqual(Document.restore(e.document.export()).text, history[-1])

    def test_peer(self):
        e = Editor(Document("ab", actor=1))
        remote = e.document.fork(actor=2)
        e.select(2)
        e.insert("cd")
        remote.edit(0, 1, "")
        e.receive(remote.export())
        self.assertFalse(e.undo())
        self.assertEqual(e.tree.text(), "bcd")
        self.assertEqual(e.point, 3)
        e.insert("e")
        self.assertFalse(e.receive(remote.export()))
        self.assertTrue(e.undo())
        remote.receive(e.document.export())
        self.assertEqual(remote.text, "bcd")

    def test_save(self):
        with TemporaryDirectory() as root:
            image = Path(root)/"fs"
            format_volume(image, blocks=80)
            with Volume(image) as fs:
                fs.mkdir("repo")
                wallet = Wallet.attach(fs, "repo", RW)
                with self.assertRaises(PermissionError):
                    Editor().save()
                with self.assertRaises(FileNotFoundError):
                    Editor.open(wallet, "new")
                e = Editor.open(wallet, "new", create=True)
                self.assertTrue(e.dirty)
                e.insert("Δ")
                e.save()
                self.assertFalse(e.dirty)
                a = Editor.open(wallet, "new")
                a.insert("edit")
                a.save()
                e.insert("conflict")
                with self.assertRaises(OSError) as stale:
                    e.save()
                self.assertEqual(stale.exception.errno, errno.ESTALE)
                self.assertTrue(e.dirty)
                self.assertEqual(wallet.read("new").decode(), "editΔ")
                e.save(wallet=wallet, name="backup")
                e.undo()
                self.assertTrue(e.dirty)
                e.undo(redo=True)
                self.assertFalse(e.dirty)
                with self.assertRaises(PermissionError):
                    Editor.open(wallet.project(RO, RO), "backup").save()
                with self.assertRaises((ValueError, PermissionError)):
                    Editor.open(wallet, "../escape", create=True)
            with Volume(image) as fs:
                self.assertEqual(fs.read("repo/backup").decode(), "Δconflict")


if __name__ == "__main__":
    unittest.main(verbosity=2)

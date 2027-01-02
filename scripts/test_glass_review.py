"""Bind review to the actual scanout, not to a request for a future frame."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from glass_chrome import tray
from glass_desktop import CONDUIT, Desktop, FOLIO, Presenter
from oxbow import Volume, format_volume
from test_atelier_review import MOON, PAIR, file, plan
from test_glass_desktop import options


def settings(path, raw=PAIR):
    format_volume(path)
    with Volume(path) as fs:
        fs.mkdir("work")
        fs.write("work/main.ves", MOON.encode())
    args = options()
    args.image, args.cwd, args.write, args.review = str(path), "work", True, raw
    return args


class Workspace(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))/"file.ox"

    def test_scanout(self):
        args = settings(self.path)
        with Desktop(args, 1080, 690) as d, Presenter() as presenter:
            self.assertEqual(d.desk.front, FOLIO)
            self.assertTrue(d.desk.seat.xray)
            d.key("return", ctrl=True)
            packet = d.scene().finish().packet
            self.assertIn(b"Review workspace changes", packet)
            self.assertIn(b"UTF-8 bytes [13, 16)", packet)
            d.key("return", ctrl=True)
            self.assertEqual(d.wallet.read("main.ves"), MOON.encode())
            frames = []
            presenter.present(d, frames.append)
            self.assertTrue(frames)
            self.assertEqual(d.visible_review, d.review())
            d.key("return", ctrl=True)
            self.assertFalse(d.desk.seat.xray)
            self.assertIsNone(d.inspector)
            editor = d.apps[FOLIO].editor
            self.assertFalse(editor.dirty)
            self.assertEqual(editor.tree.text(), "🌘 sum → sum\n")
            self.assertIn(b"fn sum", d.wallet.read("new.ves"))
        with Volume(self.path) as fs:
            self.assertEqual(fs.read("work/main.ves"), "🌘 sum → sum\n".encode())

    def test_pages(self):
        danger = "\x1b[0m\n\u202e"+"x"*1100
        args = settings(self.path, plan(file("main.ves", MOON, (0, 17, danger))))
        with Desktop(args, 640, 440) as d:
            self.assertIn(b"\\u001b[0m\\n\\u202e", d.scene().finish().packet)
            page = d.inspector
            self.assertGreater(len(page.pages), 2)
            for _ in range(len(page.pages)):
                d.key("pagedown")
            d.scene()
            d.presented(d.review_frame)
            d.key("return", ctrl=True)
            self.assertIs(d.inspector, page)
            self.assertIn("every page", d.status)
            self.assertEqual(d.wallet.read("main.ves"), MOON.encode())
            d.resize(720, 500)
            d.scene()
            self.assertEqual(page.index, 0)
            self.assertFalse(page.seen)
            while True:
                d.scene()
                d.presented(d.review_frame)
                if page.index == len(page.pages)-1:
                    break
                d.key("right")
                self.assertIsNone(d.visible_review)
            d.key("return", ctrl=True)
            self.assertEqual(d.wallet.read("main.ves"), danger.encode())

    def test_drop(self):
        with Desktop(settings(self.path), 960, 590) as d:
            d.scene()
            old = d.review_frame
            d.key("escape")
            d.presented(old)
            self.assertIsNone(d.visible_review)
            d.key("return", ctrl=True)
            self.assertIsNone(d.inspector)
            self.assertEqual(d.wallet.read("main.ves"), MOON.encode())
            with self.assertRaises(FileNotFoundError):
                d.wallet.read("new.ves")

    def test_stage(self):
        a = settings(self.path)
        a.stage = True
        with Desktop(a, 1080, 690) as d:
            self.assertEqual(d.desk.front, CONDUIT)
            self.assertFalse(d.desk.seat.xray)
            self.assertIn(b"Staged", d.scene().finish().packet)
            d.text("unfinished")
            d.show(FOLIO)
            d.text("keep this")
            editor = d.apps[FOLIO].editor
            d.show(CONDUIT)
            r = tray(1080)
            d.pointer("down", r.x+3, r.y+3)
            d.pointer("up", r.x+3, r.y+3)
            self.assertTrue(d.desk.seat.xray)
            self.assertEqual(d.desk.front, FOLIO)
            packet = d.scene().finish().packet
            self.assertIn(b"lookup + read + create + truncate", packet)
            d.presented(d.review_frame)
            d.key("return", ctrl=True)
            self.assertFalse(d.desk.seat.xray)
            self.assertIsNone(d.inspector)
            self.assertIs(d.apps[FOLIO].editor, editor)
            self.assertTrue(editor.dirty)
            self.assertEqual(d.console.line, "unfinished")
            self.assertEqual(d.wallet.read("main.ves"), "🌘 sum → sum\n".encode())

    def test_local_changes(self):
        a = settings(self.path)
        a.file, a.stage = "./main.ves", True
        with Desktop(a, 1080, 690) as d:
            d.text("local")
            d.key("f12")
            d.scene()
            d.presented(d.review_frame)
            d.key("return", ctrl=True)
            self.assertIn("pending edits", d.status)
            self.assertTrue(d.desk.seat.xray)
            d.key("escape")
            self.assertTrue(d.apps[FOLIO].editor.dirty)
            self.assertEqual(d.wallet.read("main.ves"), MOON.encode())
            self.assertFalse(d.wallet._cwd.image._leases)


if __name__ == "__main__":
    unittest.main(verbosity=2)

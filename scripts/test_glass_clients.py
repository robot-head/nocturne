from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import glass_chrome as ui
from glass_console import ConsoleApp
from glass_folio import FolioApp, find
from glass_input import Seat
from glass_manager import Manager, Rect
from glass_render import Scene
from glass_terminal import Console
from oxbow import Volume, format_volume
from sumtree import SumTree
from wallet import Wallet, RW
from workspace_doc import Document


class Apps(unittest.TestCase):
    def test_search(self):
        tree = SumTree.from_text("x"*4094+"ψγλ"+"a"*6000)
        self.assertEqual(find(tree, "xψγ", 0), 4093)
        self.assertEqual(find(tree, "ψγλ", 4095), 4094)
        self.assertEqual(find(tree, "x", 4099), 0)
        self.assertIsNone(find(tree, "λψ", 8000))

    def test_editor(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/"fs"
            format_volume(path, blocks=70)
            with Volume(path) as volume:
                volume.mkdir("code")
                wallet = Wallet.attach(volume, "code", RW)
                app = FolioApp(wallet)
                app.key("f", True, False)
                app.insert("old.tick")
                app.key("return", False, False)
                self.assertEqual(app.selection(app.version()), "old.tick")
                app.key("c", True, False)
                app.key("end", True, False)
                app.insert(" // ")
                app.key("v", True, False)
                self.assertTrue(app.editor.tree.text().endswith("// old.tick"))
                with self.assertRaises(ValueError):
                    app.prompt("open")
                app.prompt("save")
                app.insert("night.ves")
                app.key("return", False, False)
                self.assertEqual(app.note, "night.ves")
                self.assertEqual(wallet.read("night.ves").decode(), app.editor.tree.text())
                wallet.write("new.ves", b"abc")
                app.prompt("open")
                app.insert("new.ves")
                app.key("return", False, False)
                self.assertEqual(app.editor.tree.text(), "abc")
                app.paint(Scene(360, 200), Rect(0, 0, 316, 154), True, True)
                app.pointer("down", 62, 23)
                app.pointer("up", 135, 23)
                self.assertEqual(app.selection(app.version()), "abc")

    def test_render(self):
        seat = self.enterContext(Seat())
        term = self.enterContext(Console(Wallet(), SimpleNamespace(store=None, vault=None)))
        con = ConsoleApp(term)
        con.start()
        folio = FolioApp(Wallet())
        apps = {2: con, 3: folio}
        desk = Manager(seat, 1580, 960)
        desk.open(2, Rect(50, 150, 825, 566))
        desk.open(3, Rect(900, 110, 642, 626))
        for width, height in ((1580, 960), (640, 440)):
            desk.resize(width, height)
            scene = Scene(width, height, ui.INK)
            ui.wallpaper(scene)
            for owner in desk.visible():
                ui.window(scene, desk.bounds(owner), apps[owner], owner=owner, focus=owner == desk.front,
                          xray=width < 900, mouse=(30, 70), clock=True)
            ui.dock(scene, desk, apps, (10, 10))
            ui.bar(scene, desk, apps)
            batch = scene.finish()
            self.assertGreater(batch.submitted, 100)
            self.assertEqual((batch.width, batch.height), (width, height))
        with self.assertRaises(ValueError):
            con.paste(Document("exit\n"))
        con.paint(Scene(640, 440), Rect(0, 0, 440, 200), True, False)
        x, y = con.state[:2]
        con.pointer("down", x, y)
        con.pointer("up", x+100, y+45)
        self.assertTrue(con.selection(con.version()))
        term.tape.put("changed\n", "output")
        self.assertFalse(con.has_selection())



if __name__ == "__main__":
    unittest.main(verbosity=2)

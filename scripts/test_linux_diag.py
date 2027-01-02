"""Compiler location units, guest path rejection and version-bound GlassTerm/Folio links."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from aegis_vm import Result
from glass_desktop import CONDUIT, FOLIO, Desktop
from linux_diag import diagnostic
from linux_project import Project
from oxbow import Volume, format_volume
from test_glass_desktop import options
from wallet import RO, Wallet

DATA = "fn 🌙(α) {\n  let β = missing;\n}\n".encode()
START = DATA.index(b"missing")
END = START+7


def gcc(file, line=2, start=12, finish=18):
    def point(n):
        return {"file": file, "line": line, "byte-column": n}
    return [{"kind": "error", "locations": []}, {"kind": "error", "message": "user text",
            "locations": [{"caret": point(start), "finish": point(finish)}]}]


def rust(start=START, end=END):
    return {"reason": "compiler-message",
            "message": {"level": "error", "spans": [{"is_primary": True, "file_name": "./entry.c",
                         "byte_start": start, "byte_end": end}]}}


def clang(col=4):
    here = {"artifactLocation": {"uri": "file:///workspace/entry.c"},
            "region": {"startLine": 1, "startColumn": col, "endColumn": 6}}
    return {"runs": [{"results": [{"level": "error", "locations": [{"physicalLocation": here}]}]}]}


def report(data):
    return Result(1, b"", b"untrusted", None) if data is None else Result(
        1, b"", json.dumps(data, indent=2, ensure_ascii=True).encode())


class Input(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))/"volume"
        format_volume(self.path)
        with Volume(self.path) as volume:
            volume.mkdir("home")
            volume.mkdir("home/src")
            volume.write("home/src/entry.c", DATA)
            volume.write("outside", DATA)

    def test_compilers(self):
        with Volume(self.path) as volume:
            wallet = Wallet.attach(volume, "home", RO)
            with Project.open(volume, "home/src") as p:
                for row in (gcc("entry.c"), gcc("/workspace/entry.c"), rust()):
                    exc = diagnostic(p, report(row))
                    self.assertEqual(exc.at, START)
                    self.assertEqual(exc.source.end, END)
                    self.assertEqual(exc.undo, 0)
                    self.assertNotIn("user text", str(exc))
                    path, item, a, b = exc.source.resolve(wallet)
                    self.assertEqual(path, b"src/entry.c")
                    self.assertEqual(item.data.decode()[a:b], "missing")
                pin = diagnostic(p, report(clang())).source
                self.assertEqual(DATA[pin.start:pin.end].decode(), "🌙")
            volume.write("home/src/entry.c", b"replacement")
            with self.assertRaises(ValueError):
                pin.resolve(wallet)

    def test_reject(self):
        with Volume(self.path) as volume, Project.open(volume, "home/src") as p:
            for invalid in (None, [], {"level": "error"}, [4], gcc("/tmp/entry.c"),
                            gcc("../outside"), gcc("/workspace/../entry.c"),
                            gcc("entry.c", line=0), gcc("entry.c", start=99),
                            rust(4, 8), rust(-1), rust(END, START), rust(True),
                            clang(5), gcc("unknown.c")):
                self.assertIsNone(diagnostic(p, report(invalid)), invalid)
            self.assertIsNone(diagnostic(p, Result(0, b"", report(rust()).stderr)))
            self.assertIsNone(diagnostic(None, report(rust())))
            self.assertIsNone(diagnostic(p, Result(2, b"", b"("*65536+b"\n\xff")))
            stream = b"bad\n"+json.dumps(rust()).encode()+b"\n"
            self.assertEqual(diagnostic(p, Result(1, b"", stream)).source.start, START)

    def test_desktop(self):
        class Devbox:
            def execute(self, *args, **kwargs):
                return report(gcc("entry.c"))
        args = options()
        args.image, args.cwd, args.write = self.path, "home", True
        with Desktop(args, 1480, 836) as d:
            # Use a test service in the session. No guest tool runs for this unit test.
            from wallet import Right
            t = d.console
            t.runtime.services.devbox = Devbox()
            t.runtime.wallet = Wallet.attach(t.runtime.mount, "home", RO | Right.DEVBOX)
            t.insert('let cap src = path"src"; crucible [@cwd=src] exec -- gcc entry.c')
            t.submit()
            self.assertEqual(t.poll(wait=True), 2)
            d.changed()
            d.scene(cursor=False)
            self.assertTrue(d.apps[CONDUIT].sources)
            d.key("f8")
            self.assertEqual(d.desk.front, FOLIO)
            editor = d.apps[FOLIO].editor
            self.assertEqual(editor.name, "src/entry.c")
            self.assertEqual(editor.selected(), "missing")
            d.show(CONDUIT)
            editor.insert("edit")
            d.scene(cursor=False)
            d.key("f8")
            self.assertEqual(d.desk.front, CONDUIT)
            self.assertTrue(editor.dirty)
            editor.undo()
            d.wallet.write("src/entry.c", b"changed")
            d.scene(cursor=False)
            d.key("f8")
            self.assertEqual(d.desk.front, CONDUIT)
            self.assertEqual(editor.selected(), "missing")


if __name__ == "__main__":
    unittest.main()

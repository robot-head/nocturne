from threading import Event
from types import SimpleNamespace
import unittest

from glass_terminal import Console, LINE, Line, SCROLLBACK, Tape
from glass_console import CARD, GLYPH, ConsoleApp, reflow
from glass_manager import Rect
from glass_render import Scene
from prism_schema import CliDiag
from wallet import Wallet


class GlassTerm(unittest.TestCase):
    def setUp(self):
        args = SimpleNamespace(store=None, vault=None)
        self.term = Console(Wallet(), args, connections=lambda: {"ide": "Folio attached"})
        self.addCleanup(self.term.close)

    def command(self, line, status=0):
        self.term.insert(line)
        self.term.submit()
        self.assertFalse(self.term.insert("q"))
        self.assertEqual(self.term.poll(wait=True), status)
        self.assertIsNone(self.term.poll())
        return "\n".join(row.text for row in self.term.tape.snapshot()[1])

    def test_session(self):
        t = self.term
        t.resize(88, 20)
        self.assertEqual(t.session.dimensions, (88, 20))
        t.key("clear")
        t.insert("prism sysi")
        t.key("tab")
        self.assertEqual(t.line, "prism sysinfo")
        text = self.command("")
        self.assertIn("Nocturne", text)
        self.assertIn("Folio attached", text)
        self.assertIn("Prism (", text)
        self.command("unknown", 2)
        self.assertTrue(any(row.style == "error" for row in t.tape.lines))
        self.command("exit")
        self.assertTrue(t.runtime.exit)

    def test_input(self):
        t = self.term
        t.insert("xy")
        for name in ("home", "delete", "end", "backspace"):
            t.key(name)
        self.assertEqual(t.line, "")
        t.insert("q")
        t.interrupt()
        self.assertEqual(t.line, "")
        self.assertEqual(t.session.flags, 0)
        t.insert("help")
        t.key("left")
        t.key("erase")
        self.assertEqual(t.line, "p")
        for bad in ("\nexit", "a\x00", "\x1b[2J", "\u202e", "x"*(LINE+1)):
            with self.assertRaises(ValueError):
                t.insert(bad)
        t.key("end")
        t.key("erase")
        self.assertIn("sysinfo", self.command("help"))

    def test_cancel(self):
        interrupted = Event()
        interrupted.set()
        with self.assertRaises(CliDiag) as e:
            self.term.runtime.run("exit", cancel=interrupted)
        self.assertEqual(e.exception.code, "E_CANCEL")
        self.assertFalse(self.term.runtime.exit)

    def test_source_span(self):
        from unittest.mock import patch
        t = self.term
        app = ConsoleApp(t)
        t.key("clear")
        source = 'vscan "β" |> vsort --bad'
        with patch.object(t.tape, "link", wraps=t.tape.link) as link:
            self.command(source, 2)
            record = link.call_args.args[1]
        self.assertEqual(record["start"], source.encode().index(b"--bad"))
        self.assertEqual(record["end"], len(source.encode()))
        self.assertEqual(record["context"], "Redacted")
        box = Rect(0, 0, 492, 235)
        app.paint(Scene(box.w, box.h), box, True, True)
        left, top, _, step = app.state[:4]
        pos = next(i for i, row in enumerate(app.page) if row[3] == "error")
        app.pointer("down", left+4, top+pos*step+2)
        app.pointer("up", left+4, top+pos*step+2)
        self.assertEqual(app.selection(app.version()), "--bad")
        self.assertEqual(t.line, "")
        self.assertFalse(t.busy)
        t.tape.put("new output\n", "output")
        app.pointer("down", left+4, top+pos*step+2)
        self.assertFalse(app.has_selection())
        self.assertFalse(app.key("f8", False, False))
        self.assertEqual(t.line, "")

    def test_sysinfo_reflow(self):
        t = self.term
        original = t.tape.snapshot()[1]
        # Keep the host label length deterministic on long-named runners.
        test = list(original)
        test[3] = Line(GLYPH[2].ljust(19)+"vesh @ test-pod0  •  wallet [cwd:none | net:none]", "output")
        tight, _ = reflow(test, 59)
        self.assertEqual(tight[4].text, GLYPH[3].ljust(19)+"wallet [cwd:none | net:none]")
        self.assertEqual(reflow(test, 95)[0], test)
        smallest, _ = reflow(test, 38)
        self.assertEqual(smallest[4].text, "wallet [cwd:none | net:none]")
        t.key("clear")
        app = ConsoleApp(t)
        self.command("prism sysinfo")
        original = t.tape.snapshot()
        app._rows(120, 24)
        self.assertEqual(tuple(row[2][:39] for row in app.page[1:]), CARD)
        app._rows(64, 24)
        self.assertEqual(len(app.page), len(CARD)+1)
        self.assertEqual(app.page[1][3], "account")
        self.assertTrue(app.page[3][2].startswith("OS:       Nocturne"))
        start = app.page[3][0]
        app.chosen = app.displayed, (start, 0), (start+1, 4)
        self.assertEqual(app.selection(app.version()), original[1][start].text[39:]+"\nISA:")
        app._rows(120, 24)
        self.assertFalse(app.has_selection())
        self.assertEqual(t.tape.snapshot(), original)
        t.tape.put(CARD[0]+"account\n", "output")
        app._rows(57, 24)
        self.assertEqual(app.page[-1][2], CARD[0]+"account")

    def test_wrapped_source(self):
        t = self.term
        app = ConsoleApp(t)
        t.key("clear")
        self.command('vscan --invalid "'+"β"*650+'"', 2)
        box = Rect(0, 0, 340, 180)
        app.paint(Scene(box.w, box.h), box, True, True)
        self.assertFalse(any("--invalid" in row[2] for row in app.page))
        self.assertTrue(app.key("f8", False, False))
        self.assertEqual(app.selection(app.version()), "--invalid")
        app.paint(Scene(box.w, box.h), box, True, True)
        self.assertTrue(any("--invalid" in row[2] for row in app.page))
        self.assertFalse(t.busy)
        t.tape.put("x\n"*(SCROLLBACK-1), "output")
        app.paint(Scene(box.w, box.h), box, True, True)
        self.assertFalse(app.key("f8", False, False))
        self.assertFalse(app.has_selection())

    def test_diagnostics_are_inert(self):
        from unittest.mock import patch
        t = self.term
        t.key("clear")
        app = ConsoleApp(t)
        text = self.command('vscan secret"not-in-the-transcript"', 2)
        self.assertNotIn("not-in-the-transcript", text)
        self.command('vscan "unfinished', 2)
        self.command('vscan --bad "'+"n"*2100+'"', 2)
        with patch.object(t.runtime, "execute", side_effect=CliDiag("E_READ", 0, "input unavailable")):
            self.command("vscan test", 2)
        t.tape.put("E_COMMAND at byte 0: unsolicited\n", "output")
        self.assertTrue(all(line.source is None for line in t.tape.snapshot()[1]))
        app.paint(Scene(640, 310), Rect(0, 0, 640, 310), True, True)
        self.assertFalse(app.key("f8", False, False))
        self.assertFalse(app.has_selection())

    def test_range_validation(self):
        tape = Tape()
        old = tape.put("x\n", "prompt")
        prompt = tape.put("β\n", "prompt")
        tape.put("error\n", "error")
        for start, end in ((0, 1), (1, 2), (1, 1), (0, 3)):
            tape.link(prompt, {"start": start, "end": end})
        tape.link(old, {"start": 0, "end": 1})
        self.assertIsNone(tape.snapshot()[1][-1].source)

    def test_output(self):
        tape = Tape()
        tape.put("a"*LINE+"b\n", "output")
        _, rows = tape.snapshot()
        self.assertEqual([len(r.text) for r in rows], [LINE, 1])
        tape.put("a\n"*3000+"b", "output")
        tape.put("x\x00", "error")
        _, rows = tape.snapshot()
        self.assertLessEqual(len(rows), SCROLLBACK+1)
        self.assertEqual(rows[-2].text, "b")
        self.assertEqual(rows[-1].text, "x�")


if __name__ == "__main__":
    unittest.main(verbosity=2)

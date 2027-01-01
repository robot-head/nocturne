from threading import Event
from types import SimpleNamespace
import unittest

from glass_terminal import Console, LINE, SCROLLBACK, Tape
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

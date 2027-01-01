from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from atelier_review import Review
from atelier_unit import unit
from oxbow import Volume, format_volume
from test_atelier_review import plan, file
from wallet import RW, Wallet

SOURCE = """pub fn answer() -> u64 { 41 }
test {
    fn test_answer() -> bool { answer() == 42 }
    fn test_typo() -> bool { answer() == 41 }
}
"""


class Unit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runner = unit()

    def test_standalone(self):
        run = self.runner.test
        data = SOURCE.encode()
        self.assertTrue(run(data, "test_typo").passed)
        for changed, entry in (
                (data, "test_missing"),
                (data, "test_answer"),
                (data.replace(b"41 }", b"false }"), "test_typo"),
                (data[:-3], "test_typo"),
                (b"fn test_number() -> u64 { 1 }", "test_number"),
                (b"fn test_fail() -> bool { false }", "test_fail"),
                (b"fn test_inf() -> bool { loop { } }", "test_inf")):
            with self.subTest(entry=entry, data=changed):
                self.assertFalse(run(changed, entry).passed)
        self.assertEqual(run(data[:-3], "test_typo").status, "syntax")
        self.assertFalse(run(data, "test_typo", fuel=1).passed)
        self.assertTrue(run(data, "test_typo").passed)
        for entry in ("", "main", "test_()", "test_1\n", "test_"+"x"*124):
            with self.assertRaises(ValueError):
                run(data, entry)

    def test_staged(self):
        path = Path(self.enterContext(TemporaryDirectory()))/"work"
        format_volume(path)
        with Volume(path) as fs:
            fs.mkdir("work")
            wallet = Wallet.attach(fs, "work", RW)
            wallet.write("a.ves", SOURCE.encode())
            head = fs.generation
            at = SOURCE.index("41")
            for case, expected in (("test_answer", True), ("test_typo", False)):
                raw = plan(file("a.ves", SOURCE, (at, at+2, "42"), tests=[case]))
                with Review(wallet, raw) as r:
                    self.assertEqual(r.passed, expected, r.tests)
                self.assertEqual(fs.generation, head)
                self.assertEqual(wallet.read("a.ves"), SOURCE.encode())


if __name__ == "__main__":
    unittest.main(verbosity=2)

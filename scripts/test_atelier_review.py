"""Whole-draft review, cancellation and stale handoff checks on real Oxbow pages."""
from dataclasses import replace
import errno
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from blake3 import blake3
from atelier_review import Review
from atelier_unit import Verdict
from glass_input import Focus, Gesture, Seat
from oxbow import Volume, format_volume
from rv64 import ROOT
from wallet import RO, RW, Wallet


def file(path, before, *edits, tests=()):
    root = None if before is None else blake3(before.encode()).hexdigest()
    return dict(path=path, before=root, tests=tests,
                edits=[dict(start=start, end=end, text=text) for start, end, text in edits])


def plan(*files):
    return json.dumps(dict(format=1, files=files)).encode()


MOON = "🌘 old → old\n"
PAIR = plan(file("main.ves", MOON, (5, 8, "sum"), (13, 16, "sum")),
            file("new.ves", None, (0, 0, "fn sum() -> u64 { 42 }\n")))


class ReviewTests(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(TemporaryDirectory()))/"code"
        format_volume(path)
        self.fs = self.enterContext(Volume(path))
        self.fs.mkdir("workspace")
        self.wallet = Wallet.attach(self.fs, "workspace", RW)
        self.wallet.write("main.ves", MOON.encode())
        self.head = self.fs.generation

    def seat(self):
        s = self.enterContext(Seat())
        f = Focus(3, 1)
        s.select(f)
        return s, f

    def unchanged(self):
        self.assertEqual(self.fs.generation, self.head)
        self.assertEqual(self.wallet.read("main.ves"), MOON.encode())
        with self.assertRaises(FileNotFoundError):
            self.wallet.read("new.ves")

    def test_preview_command(self):
        image = Path(self.enterContext(TemporaryDirectory()))/"code"
        format_volume(image)
        with Volume(image) as fs:
            fs.mkdir("work")
            fs.write("work/main.ves", MOON.encode())
            head = fs.generation
        cmd = [ROOT/"bin/atelier", "preview", "-", "--image", image, "--cwd", "work"]
        process = subprocess.run(cmd, input=PAIR, capture_output=True)
        self.assertEqual(process.returncode, 0, process.stderr)
        result = json.loads(process.stdout)
        self.assertTrue(result["preview"])
        self.assertEqual(result["generation"], head)
        self.assertEqual(result["files"][0]["changes"][1]["removed"], "old")
        self.assertTrue(result["files"][1]["create"])
        self.assertEqual(len(bytes.fromhex(result["root"])), 32)
        with Volume(image) as fs:
            self.assertEqual(fs.generation, head)
            self.assertEqual(fs.read("work/main.ves"), MOON.encode())
            with self.assertRaises(FileNotFoundError):
                fs.read("work/new.ves")
        stale = plan(file("main.ves", "other", (0, 1, "a")))
        denied = subprocess.run(cmd, input=stale, capture_output=True)
        self.assertNotEqual(denied.returncode, 0)
        self.assertIn(b"stale base file", denied.stderr)
        self.assertFalse(denied.stdout)

    def test_atomic(self):
        with Review(self.wallet, PAIR) as r:
            a, b = r.files
            self.assertEqual(a.source.text(), MOON)
            self.assertEqual(a.result.text(), "🌘 sum → sum\n")
            self.assertTrue(b.create)
            self.unchanged()
            s, f = self.seat()
            action = r.action
            with self.assertRaises(PermissionError):
                r.approve(s, f, action)
            s.physical(Gesture.ATTENTION)
            for shown, target in ((None, f), (replace(action, root="wrong"), f),
                                  (action, Focus(4, 2))):
                with self.assertRaises(PermissionError):
                    r.approve(s, target, shown)
            self.unchanged()
            self.assertEqual(r.approve(s, f, action), self.head+1)
            self.assertFalse(s.xray)
            self.assertEqual(self.wallet.read("main.ves"), a.result.text().encode())
            self.assertEqual(self.wallet.read("new.ves"), b.result.text().encode())
            s.physical(Gesture.ATTENTION)
            with self.assertRaises(PermissionError):
                r.approve(s, f, action)

    def test_abort(self):
        with Review(self.wallet, PAIR):
            self.unchanged()
        self.unchanged()
        read = self.wallet.project(RO, RW)
        with self.assertRaises(PermissionError):
            Review(read, PAIR)
        for raw in (b'{"format":1,"format":1,"files":[]}', b"[]", PAIR.replace(b"13", b"10", 1),
                    plan(file("../wrong", None, (0, 0, "x"))),
                    plan(file("main.ves", MOON, (1, 2, "x"))),
                    plan(file("main.ves", MOON, (0, 5, "x"), (4, 8, "y"))),
                    plan(file("main.ves", MOON, (0, 0, "x")), file("main.ves", MOON, (0, 0, "y"))),
                    plan(file("new.ves", None, (0, 0, "x")), file("main.ves", "old", (0, 0, "y"))),
                    plan(file("main.ves", MOON, (0, 0, "x"), tests=["test_foo()/"])),
                    plan(file("main.ves", None, (0, 0, "x")))):
            with self.subTest(row=raw[:30]), self.assertRaises((ValueError, OSError, IndexError)):
                with Review(self.wallet, raw):
                    pass
            self.unchanged()
            self.assertFalse(self.fs._leases)

    def test_stale(self):
        with Review(self.wallet, PAIR) as r:
            s, f = self.seat()
            s.physical(Gesture.ATTENTION)
            self.wallet.write("main.ves", b"edited")
            with self.assertRaises(OSError) as error:
                r.approve(s, f, r.action)
            self.assertEqual(error.exception.errno, errno.EAGAIN)
            self.assertIsNone(r.action)
        self.assertEqual(self.wallet.read("main.ves"), b"edited")
        with self.assertRaises(FileNotFoundError):
            self.wallet.read("new.ves")

    def test_failed(self):
        seen = []
        def failed(src, entry):
            seen.append((src, entry))
            return Verdict(False, "failed")
        raw = plan(file("main.ves", MOON, (0, 17, "bad"), tests=["test_case"]))
        with Review(self.wallet, raw, run=failed) as r:
            self.assertEqual(seen, [(b"bad", "test_case")])
            self.assertFalse(r.passed)
            s, f = self.seat()
            s.physical(Gesture.ATTENTION)
            with self.assertRaises(PermissionError):
                r.approve(s, f, r.action)
        self.unchanged()


if __name__ == "__main__":
    unittest.main(verbosity=2)

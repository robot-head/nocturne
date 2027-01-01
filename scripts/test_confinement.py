"""Exercise the linked renderer filter and bounded host pipe."""
import os
from pathlib import Path
import signal
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import lumen_dom
from rv64 import ROOT


class Boundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(cls.enterClassContext(TemporaryDirectory()))/"boundary"
        subprocess.run([os.getenv("CC", "cc"), "-std=c11", "-O2", "-Wall", "-Wextra",
                        "-Werror", "-pthread", ROOT/"tests/confinement/worker.c",
                        ROOT/"lumen/renderer/c/confinement.c", "-o", cls.path], check=True)

    def test_pipe_and_threads(self):
        with patch.object(lumen_dom, "worker", return_value=self.path):
            for op in (b"p", b"m"):
                self.assertEqual(lumen_dom._exchange(op, 1), op)

    def test_filter(self):
        for name, op in (("read other fd", b"i"), ("write stderr", b"e"),
                         ("open", b"f"), ("socket pair", b"s"), ("child PID", b"t")):
            with self.subTest(name=name):
                result = subprocess.run([self.path], env={}, input=op, capture_output=True, timeout=3)
                self.assertEqual(result.returncode, -signal.SIGSYS)
                self.assertFalse(result.stdout or result.stderr)

    def test_output_limits(self):
        with patch.object(lumen_dom, "worker", return_value=self.path):
            for op in (b"b", b"z", b"?"):
                with self.assertRaises(lumen_dom.Invalid):
                    lumen_dom._exchange(op, 1)
            with patch.object(lumen_dom, "monotonic", side_effect=(0, 11)):
                with self.assertRaises(lumen_dom.Invalid):
                    lumen_dom._exchange(b"p", 1)

    def test_payload_shape(self):
        with patch.object(lumen_dom, "worker") as start:
            for args in ((True, 1, 1, 1, bytes(32), 40),
                         (1, 1, 1, 1, bytes(33), 40),
                         (1, 1, 1, 1, bytes(32), 41),
                         (2, 16, 257, 1, bytes(1280), 8),
                         (2, 16, 1, 2, bytes(1312), 8),
                         (3, 1, 1, 1, bytes(7), 8),
                         (4, 1, 1, 1, bytes(8), 8)):
                with self.assertRaises(lumen_dom.Invalid):
                    lumen_dom.render(*args)
            start.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)

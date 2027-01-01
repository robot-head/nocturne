"""Subprocess tests include the real argument parser, immutable mappings and Conduit."""
import json
import os
import pty
import select
import signal
from time import monotonic
from pathlib import Path
import subprocess
import tempfile
import unittest

from oxbow import Volume, format_volume
from rv64 import ROOT
from test_identity import invoke


class Cli(unittest.TestCase):
    def test_prism(self):
        self.assertEqual(json.loads(invoke("prism", "vscan", "--threads", "2", "--", "--alpha",
                                           data=b"1 --alpha")), dict(offset=2, length=7, line=1))
        self.assertEqual(invoke("prism", "vwire", "--format=unhex", data=b"ff001b"), b"\xff\0\x1b")
        self.assertEqual(invoke("prism", "vpatch", "--offset", "1", "--width=2", "--value=42",
                                "--little", data=b"abcd"), b"a*\0d")
        self.assertIn(b"ThreadCap", invoke("prism", "vscan", "--help"))
        self.assertIn(b"vscan", invoke("prism", "--help"))

    def test_scripts(self):
        source = ('let filter = "hit";\n'
                  'spawn j = vscan $filter within 10s;\n'
                  'await_job j |>> vrel --count')
        with tempfile.TemporaryDirectory() as work:
            file = Path(work)/"filter.vesh"
            file.write_text(source)
            data = Path(work)/"logs"
            data.write_bytes(b"hit x hit\n")
            with data.open("rb") as raw:
                result = subprocess.run([ROOT/"bin/vesh", file], stdin=raw, capture_output=True,
                                        check=True, timeout=180)
                self.assertEqual(json.loads(result.stdout), {"count": 2})
        self.assertEqual(json.loads(invoke("vesh", "-c", source, data=b"miss")), {"count": 0})
        self.assertEqual(json.loads(invoke("vesh", data=b'let x = "a";\nvscan $x |> vrel --count')),
                         {"count": 0})
        self.assertEqual(invoke("vesh", data=b"sysinfo\nx;\n", status=2), b"")

    def test_interrupt_prompt(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        try:
            term = subprocess.Popen([ROOT/"bin/vesh"], stdin=slave, stdout=slave, stderr=slave,
                                    start_new_session=True)
        finally:
            os.close(slave)

        def prompt(timeout=20):
            data = bytearray()
            deadline = monotonic()+timeout
            while not data.endswith(b" > "):
                left = max(0, deadline-monotonic())
                self.assertTrue(select.select([master], [], [], left)[0], data[-160:])
                part = os.read(master, 65536)
                self.assertTrue(part, data[-160:])
                data.extend(part)
            return data

        try:
            self.assertIn(b"vesh [", prompt(180))
            os.write(master, b'let pattern = "evening"\n')
            prompt()
            for _ in range(2):
                term.send_signal(signal.SIGINT)
                self.assertIn(b"vesh [", prompt())
            os.write(master, b"vscan $pattern |>> vrel --count\n")
            self.assertIn(b"count\r\n0\r\n", prompt(180))
            os.write(master, b"exit\n")
            self.assertEqual(term.wait(timeout=20), 0)
        finally:
            if term.poll() is None:
                term.terminate()
                term.wait(timeout=10)

    def test_input_timeout(self):
        with subprocess.Popen([ROOT/"bin/vesh", "-c", "spawn j = vscan within 20ms; await_job j"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as worker:
            try:
                status = worker.wait(timeout=30)
                self.assertEqual(status, 2)
                self.assertIn(b"E_TIMEOUT", worker.stderr.read())
            finally:
                if worker.poll() is None:
                    worker.kill()

    def test_file_commands(self):
        with tempfile.TemporaryDirectory() as work:
            image = Path(work)/"fs"
            format_volume(image, blocks=80)
            with Volume(image) as fs:
                fs.mkdir("home")
                fs.write("home/--arg", b"hello")
            args = ("--image", image, "--cwd", "home", "--write", "--unlink")
            removed = json.loads(invoke("prism", *args, "unlink", "--", "--arg"))
            restored = json.loads(invoke("vesh", *args, "undo", str(removed["undo"])))
            self.assertEqual(restored["undone"], removed["undo"])
            rows = json.loads(invoke("vesh", *args, "-c", "walk [@cwd=cwd] |> vrel --sum=size"))
            self.assertEqual(rows, {"sum": 5})

    def test_secret_errors(self):
        for cmd in (("prism", "--machine", "fetch", "--token=private-value", "url"),
                    ("vesh", "--machine", "-c", 'let s = secret"private-value"; vscan $s')):
            result = subprocess.run([ROOT/"bin"/cmd[0], *cmd[1:]], capture_output=True,
                                    input=b"", timeout=180)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, b"")
            self.assertNotIn(b"private-value", result.stderr)
            self.assertEqual(json.loads(result.stderr)["capability"], "Redacted")


if __name__ == "__main__":
    unittest.main(verbosity=2)

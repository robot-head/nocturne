"""No terminal controls can be synthesized by StageWorker's output."""
from io import BytesIO
import json
import os
import select
import subprocess
from tempfile import TemporaryFile
import unittest

from conduit import DIAG, Operation, ROOT, Session, TABLE, viewport
from conduit_stage import Stage
from prism_columns import Batch
from prism_schema import CliDiag


class Remote(unittest.TestCase):
    def stage(self, source, *, stdin=None):
        stage = self.enterContext(Stage(source, stdin=stdin, capacity=1))
        self.assertNotEqual(stage.process.pid, os.getpid())
        stage.frames.sock.settimeout(30)
        return stage

    def test_controls_while_full(self):
        with TemporaryFile() as src:
            src.write(b"word\n"*50000)
            src.seek(0)
            stage = self.stage("vscan", stdin=src)
            total = 0
            with stage.frames.receive() as frame:
                self.assertEqual(frame.descriptor.kind, TABLE)
                self.assertEqual(stage.frames.consumed, 0)
                self.assertEqual(stage.session.request(Operation.SUSPEND), 2)
                self.assertEqual(stage.session.request(Operation.RESIZE, viewport(120, 36)), 3)
                self.assertEqual(stage.session.dimensions, (120, 36))
                self.assertEqual(stage.session.flags, 1)
                with self.assertRaises(ValueError):
                    stage.session.request(Operation.SUSPEND)
                self.assertEqual(stage.session.request(Operation.RESUME), 4)
                self.assertEqual(stage.frames.consumed, 0)
                total += Batch.borrow(stage.layout, frame).count
            while True:
                with stage.frames.receive() as frame:
                    if frame is None:
                        break
                    total += Batch.borrow(stage.layout, frame).count
            self.assertGreater(stage.frames.consumed, 1)
            self.assertEqual(total, 50000)

    def test_attention_during_input(self):
        read, write = os.pipe()
        self.addCleanup(os.close, read)
        self.addCleanup(os.close, write)
        stage = self.stage("vscan |> vrel --count", stdin=read)
        number = stage.session.request(Operation.PROMPT)
        with self.assertRaises(ValueError):
            stage.session.request(Operation.APPROVE, number+1)
        self.assertEqual(stage.session.request(Operation.DECLINE, number), number+1)
        stage.session.request(Operation.SUSPEND)
        self.assertFalse(select.select([stage.frames.sock], [], [], 0)[0])
        stage.session.request(Operation.ATTENTION)
        self.assertEqual(stage.session.flags, 4)
        with self.assertRaises(ValueError):
            stage.session.request(Operation.RESUME)
        with stage.frames.receive() as frame:
            self.assertEqual(frame.descriptor.kind, DIAG)
            self.assertEqual(list(frame.diagnostics())[0]["context"], "Redacted")
        with stage.frames.receive() as end:
            self.assertIsNone(end)

    def test_close_and_local_failure(self):
        with Stage("vscan", stdin=subprocess.DEVNULL) as stage:
            self.assertEqual(stage.session.sequence, 1)
        self.assertIsNotNone(stage.process.poll())
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            with Stage("vscan", stdin=subprocess.DEVNULL) as stage:
                raise RuntimeError("interrupted")
        self.assertIsNotNone(stage.process.poll())

    def test_wrong_receipt(self):
        requests = []
        def mismatch(message):
            requests.append(message)
            return 0
        session = Session(deliver=mismatch)
        with self.assertRaises(ValueError):
            session.request(Operation.RESIZE, viewport(120, 40))
        self.assertEqual(session.sequence, 0)
        self.assertEqual(session.dimensions, (80, 24))
        self.assertEqual(len(requests), 1)

    def test_cli(self):
        for source, raw in (
            ("vscan aba |>> vrel --count --sum=offset", b"\n"+b"ababa"*9),
            ("vscan --metrics |>> vrel --field=@latency_us --ge=10 --sum=latency_us",
             b"1,7,80,0,0,0\n2,5,9,0,0,0"),
            ("vscan |> vrel --project=length", b"q\r\n\x1b[2J\n\x00\xff"),
        ):
            expected = subprocess.check_output([ROOT/"bin/vesh", "-c", source], input=raw, timeout=180)
            out = subprocess.run([ROOT/"bin/conduit", "--stage", source],
                                 input=raw, capture_output=True, timeout=180)
            self.assertEqual((out.returncode, out.stdout, out.stderr), (0, expected, b""))
        for source in ["vscan < file", "vscan; vscan", "vscan |> vsort",
                       'vscan secret"secret-value"', "vscan > path"]:
            with self.subTest(source=source), self.assertRaises(CliDiag):
                Stage(source)

    def test_diagnostics(self):
        with TemporaryFile() as src:
            src.write(b"1,2,\x1b[2J,4,5,6\n")
            src.seek(0)
            stage = self.stage("vscan --metrics |>> vrel --count", stdin=src)
            output, errors = BytesIO(), BytesIO()
            self.assertEqual(stage.display(output, errors), 2)
            self.assertEqual(output.getvalue(), b"")
            report = json.loads(errors.getvalue())
            self.assertEqual(report["context"], "Redacted")
            self.assertNotIn(b"2J", errors.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)

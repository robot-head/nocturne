from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from blake3 import blake3
from elftools.elf.elffile import ELFFile

from atelier_machine import inspect_revision, run, snapshot, xdp
from atelier_proof import extract, replay
from policy_model import PROGRAM
from rv64 import ROOT

INGRESS = (ROOT/"drivers/xdp/ingress.ves").read_bytes()


class Lens(unittest.TestCase):
    def test_rv64(self):
        data = PROGRAM.read_bytes()
        view = inspect_revision(data, "rv64")
        self.assertEqual(view.source, blake3(data).hexdigest())
        self.assertIn("verified", view.evidence)
        self.assertGreater(len(view.lines), 40)
        for i, row in enumerate(view.lines):
            self.assertEqual(row.address, 0x400080+i*4)
            self.assertEqual(len(bytes.fromhex(row.encoding)), 4)
            self.assertIsNone(row.source_line)
        self.assertTrue(any(l.instruction == "ret" for l in view.lines))

    def test_bpf(self):
        packet = INGRESS.splitlines()
        with TemporaryDirectory() as tmp:
            (Path(tmp)/"entry.ves").write_bytes(INGRESS)
            run(tmp, "build", "entry.ves", "--target", "bpf", "--simple", "-o", "entry.elf")
            report = run(tmp, "ebpf", "check", "entry.elf", "--stack-budget", "512", "--disassemble")
            image = (Path(tmp)/"entry.elf").read_bytes()
        status, rows = xdp(image, report, INGRESS)
        self.assertIn("512", status)
        self.assertIn(b"fn main", packet[rows[0].source_line-1])
        self.assertIn(32, {len(line.encoding) for line in rows})
        self.assertTrue(any("Helper(132)" in l.instruction for l in rows))
        elf = ELFFile(BytesIO(image))
        raw = elf.get_section_by_name("xdp").data()
        self.assertEqual(b"".join(bytes.fromhex(l.encoding) for l in rows), raw)
        with self.assertRaises(ValueError):
            xdp(image, report, b"\n"+INGRESS)
        with self.assertRaises(ValueError):
            xdp(image, report.replace(b"accepted", b"refused"), INGRESS)
        with self.assertRaises(ValueError):
            xdp(image, report.split(b"\n", 1)[1], INGRESS)
        other = (ROOT/"drivers/xdp/checksum.ves").read_bytes()
        checksum = inspect_revision(other, "bpf")
        self.assertTrue(any("Helper(181)" in l.instruction for l in checksum.lines))

    def test_lean(self):
        data = PROGRAM.read_bytes()
        model = extract(data)
        self.assertTrue(model.handlers)
        self.assertEqual(len(model.obligations), 8)
        self.assertIn("project$contract", model.model)
        self.assertEqual(model.digest, blake3(model.model.encode()).hexdigest())
        with self.assertRaises(ValueError):
            replay(data+b"\n")

    def test_inputs(self):
        for data in (b"", b"z"*262145, b"use self::test;", b'include_str("p")',
                     b"extern fn f()", b"\0", b"\xfe"):
            with self.assertRaises(ValueError):
                snapshot(data)
        with self.assertRaises(ValueError):
            inspect_revision(INGRESS, "anything")


if __name__ == "__main__":
    unittest.main(verbosity=2)

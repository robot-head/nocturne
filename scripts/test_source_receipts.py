"""Exercise cold proof generation, exact replay and independent rejection."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from proof_gate import read_report
from receipt_tools import Tools
from source_receipts import Evidence, audit, lift, produce, replay, sources, SUBJECTS


class Inputs(unittest.TestCase):
    def test_lift(self):
        actual = {k: n for k, _, n in sources()}
        self.assertEqual(actual, {k: n for row in SUBJECTS.values() for k, n in row.items()})
        self.assertEqual(len(actual), 14)
        self.assertEqual(sum(actual.values()), 34)
        subject = """const MASK: u32 = 15;
// @verify ensures result < 16
fn tail(serial: u32) -> u32 {
    serial & MASK
}"""
        self.assertTrue(lift(subject, {"tail": 1})["tail"].endswith(b"serial & 15\n}\n"))
        for text in (subject.replace("MASK:", "OTHER:"), subject.replace(": u32 =", ": u64 ="),
                     subject.replace("@verify", "verify"), subject+"\n"+subject,
                     subject.replace("// @verify", "// @verify requires serial == 0\n// @verify")):
            with self.assertRaises(ValueError):
                lift(text, {"tail": 1})


class Receipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = Tools.build(cls.enterClassContext(TemporaryDirectory()))
        cls.subjects = {k: (s, n) for k, s, n in sources()}
        cls.example, cls.count = cls.subjects["submission_tail"]
        cls.valid = audit(cls.tools, cls.example, cls.count)

    def test_all(self):
        for name, (text, posts) in self.subjects.items():
            with self.subTest(function=name):
                if name == "submission_tail":
                    evidence = self.valid
                else:
                    evidence = audit(self.tools, text, posts)
                self.assertEqual(len(evidence.claims(posts)), posts+1)

    def test_roundtrip(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.valid.write(folder)
        prior = Evidence.load(folder)
        self.assertEqual(audit(self.tools, self.example, self.count, prior), self.valid)
        forged = replace(prior, manifest=prior.manifest+b" ")
        with self.assertRaisesRegex(ValueError, "transcript changed"):
            audit(self.tools, self.example, self.count, forged)

    def test_source(self):
        wrong = self.example.replace(b"serial & 15", b"serial & 31")
        self.assertNotEqual(wrong, self.example)
        for prior in (None, self.valid.records):
            with self.assertRaisesRegex(ValueError, "refused"):
                produce(self.tools, wrong, prior)
        with self.assertRaisesRegex(ValueError, "refused"):
            produce(self.tools, b"@trusted fn assumed(x:bool) ensures x {} "
                    b"@proof fn use(x:bool) ensures x {assumed(x);assert(x);}")

    def test_frame(self):
        records = self.valid.records
        for bad in (records[:-1], records+b"x", bytes([records[0] ^ 1])+records[1:]):
            with self.assertRaisesRegex(ValueError, "refused"):
                produce(self.tools, self.example, bad)
        with self.assertRaisesRegex(ValueError, "independent receipt rejected"):
            replay(self.tools, replace(self.valid, records=records[:-1]))

    def test_frame_and_io_mutations(self):
        for function, good, bad in (
            ("eligible_pages", b"available & allowed", b"available | allowed"),
            ("clear_members", b"^ removed", b"| removed"),
            ("restore_pages", b"available | returned", b"available ^ returned"),
            ("in_progress", b"^ finished", b"| finished"),
            ("loan_offset", b"slot <<% 12", b"slot <<% 11"),
            ("physical_address", b"pte >>% 10", b"pte >>% 11"),
            ("vacant_slots", b"(live | retiring)", b"live"),
        ):
            with self.subTest(function=function):
                source, _ = self.subjects[function]
                body = source.index(b"{")
                self.assertEqual(source[body:].count(good), 1)
                changed = source[:body]+source[body:].replace(good, bad)
                prior = produce(self.tools, source)
                for records in (None, prior.records):
                    with self.assertRaisesRegex(ValueError, "refused"):
                        produce(self.tools, changed, records)

    def test_obligations(self):
        manifest = read_report(self.valid.manifest)
        claims = manifest["obligations"]
        key = claims[-1]["key"]
        claims[-1]["key"] = ("1" if key[0] == "0" else "0")+key[1:]
        changed = replace(self.valid, manifest=json.dumps(manifest).encode())
        with self.assertRaisesRegex(ValueError, "independent receipt rejected"):
            replay(self.tools, changed)
        manifest["sourceAxioms"] = ["0"*64]
        with self.assertRaisesRegex(ValueError, "trusted declarations"):
            replace(self.valid, manifest=json.dumps(manifest).encode()).claims(self.count)
        with self.assertRaisesRegex(ValueError, "unexpected source obligations"):
            self.valid.claims(self.count+1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

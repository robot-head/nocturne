"""Check the production arm transition with and without strong update refinements."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from check_lint import clean
from rv64 import ROOT, VESPER


def fragment(text, prefix):
    start = text.index(prefix)
    return text[start:text.index("\n}", start)+2]


def call(folder, verb, raw):
    path = folder/"doorbell.ves"
    path.write_text(raw)
    args = [VESPER, verb, path.name]
    if verb != "run":
        args.append("--json")
    return subprocess.run(args, cwd=folder, capture_output=True, text=True, timeout=180)


class Doorbell(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(TemporaryDirectory()))
        self.actual = (ROOT/"nucleus/src/doorbell.ves").read_text()
        self.contract = (ROOT/"contracts/doorbell.ves").read_text()

    def test_body(self):
        for start in ("pub struct ArmedQueue", "eff [] {"):
            self.assertEqual(fragment(self.actual, start), fragment(self.contract, start))
        for text in (self.actual, self.contract):
            self.assertIn("@must_inspect\npub fn arm_hardware_queue(", text)
        accepted = call(self.temp, "check", self.contract)
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertEqual(json.loads(accepted.stdout), [])
        self.assertEqual(call(self.temp, "run", self.contract).stdout.strip(), "42")

    def test_strong(self):
        for old, new in (("q.state_tag = 1;", "q.state_tag = 0;"),
                         ("q.sq_tail = next_tail;", "q.sq_tail = 0;"),
                         ("state_tag: 0, sq_tail:", "state_tag: 1, sq_tail:"),
                         ("inout q, 42", "inout q, 4096"),
                         ("q.state_tag = 1;\n    true", "q.state_tag = 1;\n    false")):
            with self.subTest(mutation=old):
                self.assertEqual(self.contract.count(old), 1)
                result = call(self.temp, "check", self.contract.replace(old, new))
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual({r["code"] for r in json.loads(result.stdout)}, {"E1599"})

    def test_inspection(self):
        # Strong-update syntax currently gives a syntax-only lint. Check
        # L0606 against the exact executable source, with typed rules on.
        clean(json.loads(call(self.temp, "lint", self.actual).stdout))
        discarded = self.actual + """
pub fn main() -> u64 {
    let mut q = disarmed();
    arm_hardware_queue(inout q, 42);
    0
}
"""
        report = json.loads(call(self.temp, "lint", discarded).stdout)
        self.assertEqual(report["skipped"], [])
        self.assertEqual([r["code"] for r in report["diagnostics"]], ["L0606"])
        self.assertIn("@must_inspect", report["diagnostics"][0]["message"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

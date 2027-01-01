"""Require exact extracted contracts, witnesses and termination under the kernel audit."""
from copy import deepcopy
import unittest

from policy_model import PREFERENCE, PROOFS, extract, lean_binary, source, verify_report


class PolicyProof(unittest.TestCase):
    def test_bindings(self):
        for model in PREFERENCE:
            with self.subTest(model=model):
                program, proofs, lean = source(model), PROOFS.read_bytes(), lean_binary()
                report = extract(model)
                audit = verify_report(report, program, proofs, lean)
                self.assertGreaterEqual(audit.constants, 9)
                self.assertEqual(len(audit.theorems), 9)
                self.assertNotIn("sorryAx", audit.axioms)
                for src, script in ((program+b" ", proofs), (program, proofs+b" ")):
                    with self.assertRaises(ValueError):
                        verify_report(report, src, script, lean)
                for change in (
                        lambda d: d["checked_preconditions"].pop("propose"),
                        lambda d: d["checked_contracts"].pop("project"),
                        lambda d: d["audit"].update(kernel_replayed=False),
                        lambda d: d["audit"]["theorems"][0]["axioms"].append("sorryAx"),
                        lambda d: d["totality"].update(select_mode="partial"),
                        lambda d: d["omitted_executable_definitions"].append("propose")):
                    bad = deepcopy(report)
                    change(bad)
                    with self.assertRaises(ValueError):
                        verify_report(bad, program, proofs, lean)

    def test_closed(self):
        with self.assertRaises(ValueError):
            source("unsupported")


if __name__ == "__main__":
    unittest.main(verbosity=2)

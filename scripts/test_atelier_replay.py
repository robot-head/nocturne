import unittest

from blake3 import blake3

from atelier_proof import replay
from policy_model import PROGRAM, PROOFS


class Replay(unittest.TestCase):
    def test_policy(self):
        data = PROGRAM.read_bytes()
        receipt = replay(data)
        self.assertEqual(receipt.source, blake3(data).hexdigest())
        self.assertEqual(receipt.proofs, blake3(PROOFS.read_bytes()).hexdigest())
        audit = receipt.certificate.audit
        closure = receipt.certificate.closure
        self.assertEqual(len(audit.theorems), 9)
        self.assertGreaterEqual(closure.checked, audit.constants)
        self.assertEqual(closure.controls, 42)
        self.assertNotIn("sorryAx", audit.axioms)
        with self.assertRaises(ValueError):
            replay(data.replace(b"grant & ceiling", b"grant | ceiling"))


if __name__ == "__main__":
    unittest.main(verbosity=2)

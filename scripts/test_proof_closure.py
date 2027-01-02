"""Control the local theorem export boundary independently of the Vesper adapter."""
import unittest

import logos
from proof_closure import _inventory, _setup, certify
from proof_gate import read_report
from workspace_proof import THEOREMS


class ExternalReplay(unittest.TestCase):
    def test_names_and_kinds(self):
        row = [[[0, "Workspace"], [0, "convergence"]], 2]
        root = ("Workspace.convergence",)
        _inventory([row], root)
        for changed in ([], [row, row], [[row[0], 1]], [[row[0], True]],
                        [[[[0, root[0]]], 2]], [[[[0, "Workspace"], [1, "convergence"]], 2]]):
            with self.assertRaises(ValueError):
                _inventory(changed, root)
        for names in ((), root*2, ("Workspace.split",)):
            with self.assertRaises(ValueError):
                _inventory([row], names)

    def test_binding(self):
        _, source, tool, lean = logos.configured()
        data = read_report((tool/"setup-receipt.json").read_bytes())
        for key, other in (("profile", "other"), ("lean_commit", "absent"),
                           ("kernel_relative_path", "elsewhere"), ("source_manifest", []),
                           ("build_output_manifest", []), ("compiler_blake3", [0]*32)):
            with self.assertRaises(ValueError):
                _setup(source, tool, lean, dict(data, **{key: other}))

    def test_dma(self):
        roots = tuple("Dma."+name for name in (
            "alignment", "inWindow", "disjoint", "unique", "decode", "encode", "exactRange",
            "lastByte", "frameBounds", "nonalias", "positiveRange", "skip", "record", "noneYet",
            "evidence", "barrier", "exactFence", "exactDrain", "exactFinish", "once", "timeout",
            "cancelAlone", "noReplay", "sticky", "mustReap", "normal", "lateCancel", "shutdown",
        ))
        proof = certify("Dma", roots, large=True)
        self.assertEqual(proof.audit.theorems, tuple(sorted(roots)))
        self.assertEqual(proof.closure.roots, roots)
        self.assertGreater(proof.closure.checked, len(roots))
        self.assertEqual(proof.closure.controls, 42)
        self.assertNotIn("sorryAx", proof.audit.axioms)

    def test_mapping(self):
        roots = tuple("Mapping."+name for name in (
            "placePerm", "placeSorted", "collectPerm", "collectSorted", "canonicalPerm",
            "canonicalSorted", "exactOrder", "subsetPerm", "noDuplicates", "oneWalk",
            "payloadSize", "fixedSize", "padInjective", "respects", "faithful", "exportExact",
            "matchesSnapshot", "residentCongruence", "digestCongruence",
        ))
        proof = certify("Mapping", roots, large=True)
        self.assertEqual(proof.audit.theorems, tuple(sorted(roots)))
        self.assertEqual(proof.closure.roots, roots)
        self.assertGreater(proof.closure.checked, len(roots))
        self.assertEqual(proof.closure.controls, 42)
        self.assertNotIn("sorryAx", proof.audit.axioms)

    def test_lineage(self):
        roots = tuple("Lineage."+name for name in (
            "parent", "pathSound", "pathComplete", "attenuation", "acyclic", "rootSafe",
            "freshKey", "oldRow", "newRow", "growEdge", "unchanged", "noOverlap", "growSafe",
            "exactCut", "noLoan", "keptAbove", "donorSurvives", "pruneEdge", "preservedEdge",
            "pruneSafe", "reclaimed", "revoked", "invariant", "monotone", "grantOrigin",
            "pruneOrigin", "provenance", "noResurrection", "revokedForever", "uniqueOwner",
            "bootAuthority", "rooted", "rootUnchanged", "noAmplification",
        ))
        proof = certify("Lineage", roots, large=True)
        self.assertEqual(proof.audit.theorems, tuple(sorted(roots)))
        self.assertEqual(proof.closure.roots, roots)
        self.assertGreater(proof.closure.checked, len(roots))
        self.assertEqual(proof.closure.controls, 42)
        self.assertNotIn("sorryAx", proof.audit.axioms)

    def test_reconcile(self):
        roots = tuple("Reconcile."+name for name in (
            "splitHorizon", "exactHorizon", "monotone", "progress", "eventuallyStable",
            "durablePlan", "noWrap", "liveGroup", "rankDecreases", "decreases", "liveQueue",
            "quiescent", "bounded", "durableTick", "faithful", "stableTrace", "attainable",
            "eventual",
        ))
        proof = certify("Reconcile", roots, large=True)
        self.assertEqual(proof.audit.theorems, tuple(sorted(roots)))
        self.assertEqual(proof.closure.roots, roots)
        self.assertGreater(proof.closure.checked, len(roots))
        self.assertEqual(proof.closure.controls, 42)
        self.assertNotIn("sorryAx", proof.audit.axioms)

    def test_machine(self):
        import machine_image
        proof = machine_image.certify()
        self.assertEqual(proof.audit.theorems, tuple(sorted(machine_image.THEOREMS)))
        self.assertEqual(proof.closure.roots, machine_image.THEOREMS)
        self.assertGreater(proof.closure.checked, len(machine_image.THEOREMS))
        self.assertEqual(proof.closure.controls, 42)
        self.assertNotIn("sorryAx", proof.audit.axioms)

    def test_workspace(self):
        result = certify("Workspace", THEOREMS)
        self.assertEqual(result.audit.theorems, tuple(sorted(THEOREMS)))
        self.assertEqual(result.closure.roots, THEOREMS)
        self.assertGreater(result.closure.checked, len(THEOREMS))
        self.assertEqual(result.closure.controls, 42)
        self.assertNotIn("sorryAx", result.audit.axioms)


if __name__ == "__main__":
    unittest.main(verbosity=2)

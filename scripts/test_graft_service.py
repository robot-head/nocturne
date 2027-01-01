from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from astral_manifest import BITS, SLOTS
from astral_policy import build
from astral_store import Publisher, Store, initialize
from graft_service import SLOT, Tenant, bridge, select, words
from prism_vault import Vault
from test_identity import invoke
from vpkg import write


class Dispatch(unittest.TestCase):
    def test_abi(self):
        self.assertEqual(set(SLOT), SLOTS)
        request = (5, 10, 9, 0, 3)
        for slot in SLOT:
            self.assertEqual(select(slot, (5, 10, 1, 2), request).index, 3)
            self.assertEqual(select(slot, (5, 10, 0, 2), request).index, 0)
            for lease, error in [((6, 10, 1, 2), 13), ((5, 9, 1, 2), 116), ((5, 10, 1, 0), 11)]:
                d = select(slot, lease, request)
                self.assertTrue(d.fallback)
                self.assertEqual((d.index, d.error), (0, error))
        history = []
        for i in range(64):
            preference = bridge().call("train", 2, words(*history))
            self.assertEqual(preference, 1 if i % 16 == 0 else 2)
            history.extend((preference-1, (preference-1)*42, 50))
        self.assertEqual(bridge().call("train", 2, words(*history, 0, 0, 0)), 0)
        self.assertEqual(bridge().call("train", 2, words(0, 1, 1 << 32)), 0)

    def test_input_grant(self):
        path = Path(self.enterContext(TemporaryDirectory()))
        db = path/"store"
        vault = self.enterContext(Vault(path))
        vault.run("create", "owner")
        mask = BITS["SchedPolicy"]
        initialize(db, [Publisher(vault.run("public", "owner"), mask)], policy=mask)
        data = BytesIO()
        write(data, build("SchedPolicy", "policy-baseline-v1", "rv64"), vault, "owner", 0)
        packet = data.getvalue()
        for grant in ((), ("--store", db), ("--grafts", db)):
            self.assertEqual(invoke("prism", *grant, "graft", "--slot=FaultPolicy",
                                    status=2, data=packet), b"")
        self.assertEqual(invoke("prism", "--store", db, "graft", "--slot=SchedPolicy",
                                status=2, data=packet), b"")
        self.assertEqual(invoke("prism", "--grafts", db, "astral", "status", status=2), b"")
        self.assertEqual(invoke("prism", "--grafts", db, "--store", db, "graft", "--slot=SchedPolicy",
                                status=2, data=packet[:-1]), b"")
        with Store(db) as store:
            self.assertFalse(store.rows)
            tenant = Tenant(store)
            self.assertFalse(tenant.live())
            self.assertIsNone(tenant.choose_live("CacheEvict", 3, 0, 1))
            with self.assertRaises(PermissionError):
                Tenant(store).choose("SchedPolicy", 1, 0, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

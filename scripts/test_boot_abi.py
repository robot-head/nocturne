"""Require the Vesper semver companion to catch each kind of ABI change."""
import json
from pathlib import Path
import tempfile
import unittest

from boot_abi import BASE, compare, verify


class Release(unittest.TestCase):
    def setUp(self):
        self.before = BASE/"rv64.json"
        self.after = Path(self.enterContext(tempfile.TemporaryDirectory()))/"rv64.json"
        self.header = json.loads(self.before.read_bytes())

    def rejected(self, path):
        self.after.write_text(json.dumps(self.header))
        result = compare(self.before, self.after)
        self.assertEqual(result["classification"], "major")
        self.assertTrue(any(issue["kind"] == "breaking" and issue["rule"] == "E0720"
                            and issue["path"] == path for issue in result["issues"]))

    def test_signature(self):
        self.header["functions"][0]["params"].pop()
        self.rejected("abi::vesper_rv_boot_entry")

    def test_foreign_capability(self):
        self.header["foreign"][0]["name"] = "Clock"
        for fn in self.header["functions"]:
            fn["foreign"] = ["Clock"]
        self.rejected("abi::foreign")

    def test_symbol(self):
        self.header["foreign"][0]["symbols"].append("timer_extra")
        self.rejected("abi::foreign")

    def test_legacy_board(self):
        # Both ports now need the same ordered MMIO and queue operations.
        self.before = BASE/"board.json"
        self.header = json.loads(self.before.read_bytes())
        names = self.header["foreign"][0]["symbols"]
        for symbol in ("disk_reset", "pci_config", "queue_address", "timebase", "vtd_window",
                       "nvme_wait", "reflection_entry", "peer_context"):
            with self.subTest(symbol=symbol):
                index = names.index(symbol)
                names.remove(symbol)
                self.rejected("abi::foreign")
                names.insert(index, symbol)

    def test_legacy_virt(self):
        self.header["foreign"][0]["symbols"].remove("reflection_entry")
        self.rejected("abi::foreign")

    def test_source_label(self):
        # Changing an argument name can leave the native calling convention
        # unchanged. The release snapshot requires an explicit update.
        self.header["functions"][0]["params"][0]["name"] = "first"
        self.after.write_text(json.dumps(self.header))
        with self.assertRaisesRegex(ValueError, "ABI drift"):
            verify(self.after.parent, "riscv64")

    def test_tile_spill(self):
        self.before = BASE/"board.json"
        self.header = json.loads(self.before.read_bytes())
        self.header["foreign"][0]["symbols"].remove("tile_save")
        self.rejected("abi::foreign")


if __name__ == "__main__":
    unittest.main(verbosity=2)

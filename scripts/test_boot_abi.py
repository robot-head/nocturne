"""Require the Vesper semver companion to catch each kind of ABI change."""
import json
from pathlib import Path
import tempfile
import unittest

from boot_abi import BASE, compare, verify
from capsule_layout import DYNAMIC_ELF, ENTRY, LOW, MAX_TEXT, STATIC_ELF, peer_base, valid_peer


class Release(unittest.TestCase):
    def test_dynamic_peer(self):
        word = DYNAMIC_ELF | (20 << 20) | 0x6ae55 | (161 << 26) | (2 << 52) | (0x9890 << 34) | (15 << 56)
        self.assertEqual(peer_base(word), ENTRY)
        self.assertTrue(valid_peer(word, 0x414000))
        self.assertFalse(valid_peer(word, 0x414000, arm16=True))
        for entry in (0, 0x413fff, 0x46ae55, 0x502000, 0x600000):
            self.assertFalse(valid_peer(word, entry))
        arm = DYNAMIC_ELF | 0xa1d84 | (188 << 26) | (0xe080 << 34) | (28 << 56)
        self.assertTrue(valid_peer(arm, ENTRY+0x69840, arm16=True))
        for bad in (arm | (1 << 20), arm | (1 << 26), arm | (1 << 52), arm | (1 << 56),
                    arm | (0xff << 44), arm & ~(255 << 26)):
            self.assertFalse(valid_peer(bad, ENTRY+0x69840, arm16=True))

    def test_peer_layout(self):
        high = STATIC_ELF | (252 << 30) | (1 << 21) | 0xc9a4e
        low = STATIC_ELF | LOW | (257 << 30) | (16 << 21) | 0xfdfb8
        large = STATIC_ELF | (288 << 30) | 0x10aa90
        self.assertTrue(valid_peer(MAX_TEXT, 0))
        self.assertTrue(valid_peer(high, ENTRY+4096))
        self.assertTrue(valid_peer(low, 0x101d4, rv64=True))
        self.assertTrue(valid_peer(large, ENTRY+4, arm16=True))
        self.assertFalse(valid_peer(high, ENTRY+4096, arm16=True))
        self.assertFalse(valid_peer(low, 0x101d4))
        self.assertFalse(valid_peer(low, 0xfdfb8, rv64=True))
        self.assertFalse(valid_peer(low, 0xffff, rv64=True))
        for word, entry in [(high, 0), (high, ENTRY), (high | 1 << 39, ENTRY+4096),
                            (high | 1 << 64, ENTRY+4096), (MAX_TEXT+1, 0),
                            (high | 0x100000, ENTRY+4096), (True, ENTRY)]:
            self.assertFalse(valid_peer(word, entry))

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
        names = self.header["foreign"][0]["symbols"]
        for symbol in ("reflection_entry", "peer_context"):
            with self.subTest(symbol=symbol):
                index = names.index(symbol)
                names.remove(symbol)
                self.rejected("abi::foreign")
                names.insert(index, symbol)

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

    def test_physical_boot(self):
        self.before = BASE/"board.json"
        self.header = json.loads(self.before.read_bytes())
        prepare = next(fn for fn in self.header["functions"] if fn["name"] == "prepare_m4")
        self.assertEqual([x["name"] for x in prepare["params"]][-4:], ["arena", "aic", "span", "uart"])
        prepare["params"].pop()
        self.rejected("abi::vesper_hal_prepare_m4")


if __name__ == "__main__":
    unittest.main(verbosity=2)

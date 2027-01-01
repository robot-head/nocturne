"""Build, sign, activate and run a closed single-origin machine from source."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from astral_machine import Plan, active, read_plan, verify_inputs
from astral_manifest import BITS
from astral_store import Publisher, Store, initialize
from console_boot import selected
from guest_network import grant
from prism_vault import Vault
from rv64 import ROOT
from test_guest_network import fixture


class BrokerProfile(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.keys = self.home/"keys"
        self.keys.mkdir(mode=0o700)
        with Vault(self.keys) as vault:
            vault.run("create", "builder")
            self.public = vault.run("public", "builder")
        self.publisher = self.home/"builder.npb"
        self.publisher.write_bytes(self.public)

    def provision(self, target, *flags):
        return subprocess.run([ROOT/"bin/astral", "init", target,
                               "--publisher", self.publisher, "--arch", "rv64", *flags],
                              capture_output=True)

    def test_grant_required(self):
        path = self.home/"forbidden"
        self.assertEqual(self.provision(path, "--allow-broker").returncode, 2)
        self.assertFalse(path.exists())

    def test_boot(self):
        with fixture() as (site, requests):
            path = self.home/"profiles"
            plan = Plan("rv64", 2, 0, True, site)
            result = self.provision(path, "--allow-boot", "diskless", "--allow-display", "--allow-broker")
            self.assertEqual(result.returncode, 0, result.stderr)
            grants = json.loads(result.stdout)["ceiling"]
            self.assertIn("NetBroker", grants)
            self.assertNotIn("FsRead", grants)
            self.assertNotIn("FsWrite", grants)
            cmd = [ROOT/"bin/astral", "machine", "--from-source", "--arch", "rv64", "--harts", "2",
                   "--display", "--local-origin", site, "--vault", self.keys, "--key", "builder"]
            data = subprocess.check_output(cmd)
            self.assertEqual(requests, [])
            for missing in ("NetBroker", "Dma"):
                reduced = plan.mask ^ BITS[missing]
                for j, (owner, issuer) in enumerate(((reduced, plan.mask), (plan.mask, reduced))):
                    denied = self.home/f"{missing}-{j}"
                    initialize(denied, [Publisher(self.public, issuer)], policy=owner)
                    with Store(denied) as store:
                        with self.assertRaises(ValueError):
                            store.stage(data)
                        self.assertEqual(store.status()["packages"], 0)
            with Store(path) as store:
                item, _ = store.stage(data)
                self.assertEqual(read_plan(item, store.arch), plan)
                self.assertEqual(item.tree.read(b"origin.v1"), site.encode("ascii"))
                self.assertIn(b"nic.json", item.tree.index.entries)
                self.assertEqual(verify_inputs(item, store.arch, plan.mask)[0], plan)
                proof = store.activate(item.number)["proof"]["machine"]
                self.assertEqual(proof["origin"], site)
                self.assertIs(proof["display"], True)
                self.assertEqual(proof["root"], item.manifest.root.hex())
                self.assertEqual((len(proof["theorems"]), proof["controls"]), (25, 42))
                self.assertEqual(requests, [])
                other = "https://nocturne.invalid"
                with patch("console_boot.boot", side_effect=AssertionError("unexpected launch")):
                    for origin in (None, other):
                        self.assertRaises(ValueError, active, store, Plan("rv64", 2, 0, True, origin))
                    self.assertRaises(ValueError, selected, store, "riscv64", 2, b"", display=True)
                    self.assertRaises(ValueError, selected, store, "riscv64", 2, b"", display=True,
                                      broker=grant(other))
                link = grant(site, local=True)
                capture = self.home/"broker.png"
                commands = f'prism net-cap\nprism fetch "{site}/"\nvscan e |>> vrel --count\n'
                out = selected(store, "riscv64", 2, commands.encode(), capture=capture, broker=link)
                self.assertEqual(requests, ["/"])
                self.assertIn(("net:broker  GET "+site+"\n").encode(), out)
                self.assertIn(b'12 bytes fetched\nvesh> vscan e |>> vrel --count\n{"count":2}\n', out)
                self.assertTrue(link.closed.is_set())
                self.assertTrue(capture.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))


if __name__ == "__main__":
    unittest.main(verbosity=2)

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
from castore_hash import digest
from console_boot import selected
from guest_network import grant
from guest_service import reduction
from prism_vault import Vault
from rv64 import ROOT
from service_note import encode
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
        for flags in (["--allow-broker"], ["--allow-keyboard"],
                      ["--allow-boot", "diskless", "--allow-keyboard"],
                      ["--allow-display", "--allow-keyboard"]):
            self.assertEqual(self.provision(path, *flags).returncode, 2)
            self.assertFalse(path.exists())
        display = self.provision(path, "--allow-boot", "diskless", "--allow-display")
        self.assertEqual(display.returncode, 0, display.stderr)
        self.assertNotIn("Input", json.loads(display.stdout)["ceiling"])

    def test_boot(self):
        with fixture() as (site, requests):
            path = self.home/"profiles"
            script = self.home/"positions.vesh"
            script.write_text("vscan e |>> vrel --field=@offset --ge=0 --count --sum=offset")
            service = reduction(script.read_bytes())
            plan = Plan("rv64", 2, 0, True, site, encode(service), keyboard=True)
            result = self.provision(path, "--allow-boot", "diskless", "--allow-display", "--allow-broker",
                                    "--allow-keyboard")
            self.assertEqual(result.returncode, 0, result.stderr)
            grants = json.loads(result.stdout)["ceiling"]
            self.assertIn("NetBroker", grants)
            self.assertIn("Input", grants)
            self.assertNotIn("FsRead", grants)
            self.assertNotIn("FsWrite", grants)
            cmd = [ROOT/"bin/astral", "machine", "--from-source", "--arch", "rv64", "--harts", "2",
                   "--display", "--keyboard", "--local-origin", site, "--service", script,
                   "--vault", self.keys, "--key", "builder"]
            data = subprocess.check_output(cmd)
            self.assertEqual(requests, [])
            for missing in ("NetBroker", "Dma", "Input"):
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
                self.assertEqual(item.tree.read(b"service.v1"), plan.service)
                self.assertEqual(item.tree.read(b"Reduction.lean"), (ROOT/"proofs/Reduction.lean").read_bytes())
                self.assertIn(b"nic.json", item.tree.index.entries)
                self.assertIn(b"keyboard.json", item.tree.index.entries)
                self.assertEqual(verify_inputs(item, store.arch, plan.mask)[0], plan)
                proof = store.activate(item.number)["proof"]["machine"]
                self.assertEqual(proof["origin"], site)
                self.assertIs(proof["display"], True)
                self.assertIs(proof["keyboard"], True)
                self.assertEqual(proof["root"], item.manifest.root.hex())
                self.assertEqual((len(proof["theorems"]), proof["controls"]), (31, 42))
                self.assertEqual(proof["service"], digest(plan.service).hex())
                self.assertEqual(proof["reduction"]["filters"], 1)
                evidence = proof["reduction"]["certificate"]["closure"]
                self.assertEqual((len(evidence["roots"]), evidence["controls"]), (19, 42))
                self.assertEqual(requests, [])
                other = "https://nocturne.invalid"
                with patch("console_boot.boot", side_effect=AssertionError("unexpected launch")):
                    for origin in (None, other):
                        self.assertRaises(ValueError, active, store,
                                          Plan("rv64", 2, 0, True, origin, plan.service, keyboard=True))
                    self.assertRaises(ValueError, selected, store, "riscv64", 2, b"", display=True,
                                      broker=grant(site, local=True), service=service)
                    self.assertRaises(ValueError, selected, store, "riscv64", 2, b"", display=True,
                                      keyboard=True, service=service)
                    self.assertRaises(ValueError, selected, store, "riscv64", 2, b"", display=True,
                                      broker=grant(other), service=service, keyboard=True)
                    for changed in (None, reduction("vscan a |>> vrel --count")):
                        self.assertRaises(ValueError, selected, store, "riscv64", 2, b"", display=True,
                                          broker=grant(site, local=True), service=changed, keyboard=True)
                link = grant(site, local=True)
                capture = self.home/"broker.png"
                commands = f'prism net-cap\nprism fetch "{site}/"\nprism service\nvscan e |>> vrel --count\n'
                out = selected(store, "riscv64", 2, commands.encode(), capture=capture, broker=link,
                               service=service, keyboard=True)
                self.assertEqual(requests, ["/"])
                self.assertIn(("net:broker  GET "+site+"\n").encode(), out)
                self.assertIn(b'12 bytes fetched\nvesh> prism service\n{"count":2,"sum":2}\n'
                              b'vesh> vscan e |>> vrel --count\n{"count":2}\n', out)
                self.assertTrue(link.closed.is_set())
                self.assertTrue(capture.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Check the live cards against the supplied glyphs and actual wallet."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from identity import account, identity, version
from oxbow import Volume, format_volume
from rv64 import ROOT


def invoke(app, *args, status=0, data=b""):
    result = subprocess.run([ROOT / "bin" / app, *args], input=data, capture_output=True, timeout=180)
    if result.returncode != status:
        raise AssertionError((result.returncode, result.stderr))
    return result.stdout


class Identity(unittest.TestCase):
    def test_boot_and_login(self):
        boot = (ROOT / "brand/boot.txt").read_bytes()
        self.assertEqual(invoke("conduit", "--boot"), boot)
        card = invoke("vesh", "--boot", "--login")
        self.assertTrue(card.startswith(boot))
        rows = card[len(boot):].decode().splitlines()
        self.assertEqual(len(rows), 7)
        self.assertEqual((rows[0], rows[6]), ("", ""))
        reference = (ROOT / "brand/login.txt").read_text().splitlines()
        for row, src in zip(rows[1:6], reference, strict=True):
            self.assertEqual(row[:17], src[:17])
        self.assertIn(f"Nocturne {version()} [Logos42:", rows[2])
        self.assertIn("•  wallet [cwd:none | net:none]", rows[3])

    def test_sysinfo(self):
        template = (ROOT / "brand/sysinfo.txt").read_text().splitlines()
        live = invoke("prism", "sysinfo").decode().splitlines()
        self.assertEqual(len(live), 13)
        self.assertEqual(live[0][39:], account())
        self.assertEqual(live[1][39:], "="*len(account()))
        for row, src in zip(live, template, strict=True):
            self.assertEqual(row[:39], src[:39])
        record = json.loads(invoke("prism", "sysinfo", "--json"))
        for row, (key, value) in zip(live[2:], list(record.items())[1:], strict=True):
            self.assertEqual(row[39:], f"{key+':':10}{value}")
        self.assertNotIn("148 .vpkg", record["Packages"])
        self.assertEqual(record["Wallet"], "[cwd:none | net:none]")
        self.assertNotIn("\x1b", identity("a\x1b]bad\n"))

    def test_wallet_badges(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "image"
            format_volume(path, blocks=64)
            with Volume(path) as fs:
                fs.mkdir("home")
            args = ("--image", path, "--cwd", "home")
            read = invoke("vesh", *args, "--login")
            self.assertIn(b"wallet [cwd:r | net:none]", read)
            record = json.loads(invoke("vesh", *args, "--write", "-c", "prism sysinfo --json"))
            self.assertEqual(record["Wallet"], "[cwd:rw | net:none]")
            self.assertIn("vesh", record["Shell"])
            self.assertEqual(invoke("vesh", "--image", path, "--cwd", "/", "--login", status=1), b"")

    def test_no_command_reexpansion(self):
        self.assertEqual(invoke("vesh", "-c", "prism sysinfo; $(id)", status=2), b"")


if __name__ == "__main__":
    unittest.main(verbosity=2)

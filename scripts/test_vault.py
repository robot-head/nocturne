"""Exercise only newly generated test keys and temporary owner-only directories."""
from pathlib import Path
import json
import tempfile
import unittest

import key_service
from prism_schema import CliDiag
from prism_vault import Vault, engine
from test_identity import invoke


class Keys(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.broker = self.enterContext(Vault(self.path))
        self.identity = json.loads(self.broker.run("create", "local"))["identity"]

    def fails(self, *args):
        with self.assertRaises(CliDiag) as error:
            self.broker.run(*args)
        self.assertEqual(error.exception.code, "E_VAULT")
        self.assertNotIn("local", repr(error.exception))

    def test_public_only(self):
        public = self.broker.run("public", "local")
        other = json.loads(self.broker.run("import", "peer", public))
        self.assertEqual(other["identity"], self.identity)
        self.fails("sign", "peer", b"test")
        for msg in (b"", b"hello", bytes(range(256))*17):
            sig = self.broker.run("sign", "local", msg)
            self.assertEqual(self.broker.run("check", "peer", sig), msg)
            self.assertEqual(key_service.verified(public, sig), msg)
            packet = self.broker.run("seal", "peer", msg)
            self.assertEqual(self.broker.run("open", "local", packet), msg)
            self.fails("open", "peer", packet)
            self.assertEqual(len(packet), len(msg)+1164)
            self.assertEqual(len(sig), len(msg)+3357)

    def test_check(self):
        self.broker.run("create", "other")
        data = b"test bytes"
        for write, read in (("sign", "check"), ("seal", "open")):
            good = self.broker.run(write, "local", data)
            self.fails(read, "other", good)
            self.fails(read, "local", good[:-1])
            self.fails(read, "local", good+b"x")
            for pos in (0, 4, 5, 7, 11, 47, 48, len(good)-1):
                bad = bytearray(good)
                bad[pos] ^= 1
                self.fails(read, "local", bytes(bad))
            ident = bytes.fromhex(self.identity)
            suite = 1 if write == "sign" else 2
            for i in range(32):
                changed = bytearray(ident)
                changed[i] ^= 128
                self.assertEqual(engine().call("inspect", good, suite, bytes(changed)), 0)

    def test_private_files(self):
        original = self.broker.run("public", "local")
        key = self.path/"local.nvk"
        self.assertEqual(key.stat().st_mode & 0o777, 0o600)
        self.fails("create", "local")
        self.fails("import", "local", original)
        self.assertEqual(self.broker.run("public", "local"), original)
        self.fails("public", "../local")
        self.fails("public", "/local")
        self.fails("import", "empty", b"")
        self.fails("import", "bad", original+b"\0")
        (self.path/"alias.nvk").symlink_to(key)
        self.fails("public", "alias")
        key.chmod(0o644)
        self.fails("public", "local")
        self.path.chmod(0o755)
        with self.assertRaises(PermissionError):
            Vault(self.path)

    def test_cli(self):
        query = ("vault", "--action=public", "--key=local")
        self.assertEqual(invoke("prism", *query, status=2), b"")
        grant = ("--vault", self.path)
        self.assertEqual(invoke("prism", *grant, *query), self.broker.run("public", "local"))
        text = 'vault [@key=vault] --action=seal --key=local |> vault [@key=vault] --action=open --key=local'
        self.assertEqual(invoke("vesh", *grant, "-c", text, data=b"hello"), b"hello")
        self.assertEqual(invoke("vesh", *grant, "-c", "try { "+text+" }", status=2), b"")


if __name__ == "__main__":
    unittest.main(verbosity=2)

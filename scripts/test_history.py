from pathlib import Path
import tempfile
import unittest

from test_identity import invoke
from vesh_history import DOMAIN, History, validate
from vesh_plan import Compiler
from wallet import Right, Wallet
from workspace import Workspace


class Redacted(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"events"
        self.wallet = Wallet(Right.NETWORK)

    def record(self, log, script):
        log.append(Compiler(self.wallet).compile(script))

    def test_record(self):
        log = History(self.path)
        self.record(log, 'let token = secret"confidential"; '
                         'fetch [@net=api_grant] --token=$token "https://example.org/a?q=private"')
        self.record(log, 'spawn personal = fork { a => vscan "path one", b => vscan "path two" } '
                         'join concat within 3s; await_job personal')
        self.record(log, 'try { vscan "redacted argument" } on_fail { sysinfo --json }')
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(log.render(), History(self.path).render())
        for secret in ("confidential", "api_grant", "example", "private", "personal",
                       "path one", "path two", "argument"):
            self.assertNotIn(secret.encode(), self.path.read_bytes())
            self.assertNotIn(secret.encode(), log.render())
        self.assertIn(b"fetch [@Redacted] --token <Redacted>", log.render())
        self.assertIn(b"fork", log.render())

    def test_divergent_devices(self):
        left, right = History(), History()
        self.record(left, "vscan needle")
        right.document = left.document.fork()
        self.record(left, "sysinfo")
        self.record(right, "vwire --format=hex")
        left.merge(right.document.encode())
        right.merge(left.document.encode())
        self.assertEqual(len(left.document), 3)
        self.assertEqual(left.render(), right.render())
        rogue = Workspace(domain=DOMAIN, document=left.document.document, validate=lambda _: None)
        rogue.edit(0, 0, (b"not part of the grammar",))
        with self.assertRaises(ValueError):
            left.merge(rogue.encode())
        self.assertEqual(left.render(), right.render())
        with self.assertRaises(ValueError):
            validate(b"vscan\nsecret")

    def test_local_readers(self):
        a, b = History(self.path), History(self.path)
        for i in range(8):
            self.record(a if i % 2 else b, "vscan a" if i % 2 else "sysinfo")
        h = History(self.path)
        self.assertEqual(len(h.document), 8)
        self.assertEqual(h.render().count(b"sysinfo"), 4)
        self.path.chmod(0o644)
        with self.assertRaises(PermissionError):
            History(self.path)
        link = self.path.with_name("alias")
        link.symlink_to(self.path)
        with self.assertRaises(OSError):
            History(link)

    def test_cli(self):
        invoke("vesh", "--history", self.path, "-c", 'vscan "local-value"', data=b"")
        invoke("vesh", "--history", self.path, "-c", 'vscan secret"miss"', status=2)
        data = invoke("vesh", "--history", self.path, "-c", "history")
        self.assertEqual(data, b"1  vscan <Redacted>\n2  history\n")
        self.assertNotIn(b"local-value", self.path.read_bytes())


if __name__ == "__main__":
    unittest.main(verbosity=2)

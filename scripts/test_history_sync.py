"""Private replicas, the typed handshake and the executable stdio peer."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import history_sync as sync
from rv64 import ROOT
from test_identity import invoke
from vesh_history import DOMAIN, History, read_existing
from vesh_plan import Compiler
from wallet import Right, Wallet
from workspace import Workspace


class Sync(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.a, self.b = self.root/"log a", self.root/"log b"
        self.compiler = Compiler(Wallet(Right.NETWORK))
        self.record(self.a, 'let key = secret"private-text"; '
                    'fetch [@net=api_grant] --token=$key "https://example.org/private"')

    def record(self, path, script):
        History(path).append(self.compiler.compile(script))

    def send(self):
        offered = sync.offer(self.a)
        return offered, sync.receive(self.b, offered)

    def test_exchange(self):
        result = invoke("vesh", "--sync-history", self.a, self.b)
        self.assertIn(b"1 local", result)
        self.assertEqual(self.b.stat().st_mode & 0o777, 0o600)
        self.record(self.a, "vscan private-pattern")
        self.record(self.b, "vwire --format=hex")
        reply = invoke("vesh", "--sync-history", self.a, "--via",
                       ROOT/"bin/vesh", "--sync-history", self.b, "--receive")
        self.assertIn(b"3 local", reply)
        self.assertEqual(self.a.read_bytes(), self.b.read_bytes())
        log = read_existing(self.b)
        self.assertEqual(log.event_count, 3)
        self.assertIn(b"fetch [@Redacted] --token <Redacted>", log.encode())
        request, answer = self.send()
        for sensitive in (b"private-text", b"api_grant", b"example.org", b"private-pattern"):
            for data in (request, answer, self.a.read_bytes(), self.b.read_bytes()):
                self.assertNotIn(sensitive, data)

    def test_retry_and_concurrent_append(self):
        first, lost = self.send()
        saved = self.b.read_bytes()
        self.assertEqual(sync.receive(self.b, first), lost)
        self.assertEqual(self.b.read_bytes(), saved)
        self.record(self.b, "sysinfo")
        request, reply = self.send()
        self.record(self.a, "vscan local")
        self.assertEqual(sync.finish(self.a, request, reply), 3)
        self.assertEqual(sync.finish(self.a, *self.send()), 3)
        self.assertEqual(self.a.read_bytes(), self.b.read_bytes())
        self.assertEqual(len(read_existing(self.a)), 3)

    def test_refuse_changed_context(self):
        request, reply = self.send()
        original = self.a.read_bytes()
        for sent, ack in ((sync.offer(self.a), reply), (request, request), (request, reply[:-1]),
                          (request, reply+b"x"), (request, reply[:-1]+bytes([reply[-1]^1]))):
            self.assertRaises(ValueError, sync.finish, self.a, sent, ack)
        old, incoming = sync.decode(request)
        empty = Workspace(domain=DOMAIN, document=incoming.document)
        bad = sync.encode(empty, old, parent=request[-32:])
        self.assertRaises(ValueError, sync.finish, self.a, request, bad)
        self.assertEqual(self.a.read_bytes(), original)
        other = self.root/"unrelated"
        self.record(other, "sysinfo")
        before = other.read_bytes()
        self.assertRaises(ValueError, sync.receive, other, request)
        self.assertEqual(other.read_bytes(), before)
        self.a.unlink()
        self.assertRaises(FileNotFoundError, sync.finish, self.a, request, reply)
        self.assertFalse(self.a.exists())

    def test_reject_unsafe_graph(self):
        other = self.root/"forbidden"
        raw = Workspace(domain=DOMAIN, validate=lambda _: None)
        raw.edit(0, 0, (b"not-a-command",))
        self.assertRaises(ValueError, sync.receive, other, sync.encode(raw, 1))
        self.assertFalse(other.exists())
        raw.edit(0, 1, ())
        self.assertRaises(ValueError, sync.encode, raw, 1)
        self.assertRaises(ValueError, sync.encode, Workspace(), 1)
        request = sync.offer(self.a)
        for frame in (request[:-1], request+b"extra", request[1:], bytes(len(request))):
            self.assertRaises(ValueError, sync.receive, self.b, frame)
            self.assertFalse(self.b.exists())
        with patch("history_sync.rendezvous.complete", side_effect=ValueError):
            self.assertRaises(ValueError, sync.receive, self.b, request)
        self.assertFalse(self.b.exists())

    def test_private_files(self):
        self.assertRaises(FileNotFoundError, sync.offer, self.b)
        self.b.symlink_to(self.a)
        self.assertRaises(OSError, sync.receive, self.b, sync.offer(self.a))
        self.b.unlink()
        self.b.write_bytes(self.a.read_bytes())
        self.b.chmod(0o644)
        self.assertRaises(PermissionError, sync.receive, self.b, sync.offer(self.a))
        self.assertEqual(invoke("vesh", "--sync-history", self.a, self.b, status=1), b"")

    def test_bounded_process(self):
        def run(code, **options):
            return sync.exchange([sys.executable, "-c", code], b"q"*200000, **options)

        echo = "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"
        self.assertEqual(run(echo), b"q"*200000)
        with patch.object(sync, "LIMIT", 4096):
            self.assertRaises(ValueError, run, echo)
        self.assertRaises(TimeoutError, run, "import time; time.sleep(30)", timeout=0.1)
        self.assertRaises(ValueError, run, "import sys; sys.stdin.buffer.read(); sys.exit(2)")


if __name__ == "__main__":
    unittest.main(verbosity=2)

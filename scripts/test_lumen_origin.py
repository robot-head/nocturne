"""Origin and context decisions need no DNS, socket or external service."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import unittest

from lumen_origin import (ALLOW, CORS, FRAME, GET, INTENT, NAVIGATE, OPAQUE, POST,
                          PREFLIGHT, SOCKET, Authority, Denied, Rule, gate, parse_url, public)

A = "https://news.example.org"
B = "https://editor.example.org"
C = "https://news.example.org:8443"
D = "http://127.0.0.1:8080"


class Origins(unittest.TestCase):
    def test_parse(self):
        u = parse_url("HtTpS://ExAMPle.Org:443?a=1")
        self.assertEqual((u.origin, u.path), ("https://example.org", "/?a=1"))
        self.assertEqual(parse_url("wss://[::0001]/test").url, "wss://[::1]/test")
        self.assertEqual(parse_url("http://[::1]:8080/").origin, "http://[::1]:8080")
        for text in ("", "/", "//example.org", "a:b", "file:///etc", "https://",
                     A+"/%zz", A+"/%", A+"\n", " "+A, A+"\x00", A+"\\", A+":0",
                     A+":65536", A+":", A+"#", "https://#foo", "https://u:p@a.b",
                     "https://a.-b", "https://a..b", "https://a.b.", "http://0177.0.0.1",
                     "http://127.1", "http://0x7f000001", "http://2130706433",
                     "https://[::ffff:7f00:1]", "https://[fe80::1%25en0]", "http://[::1]foo",
                     "http://[::1][::1]", "https://%61.b", A+"/"+"a"*8192):
            with self.subTest(text=text[:80]), self.assertRaises(Denied):
                parse_url(text)

    def test_no_ambient(self):
        with self.assertRaises(Denied):
            Authority().open(A)
        for origin in (D, "https://127.0.0.1", "https://[::1]", "https://host",
                       "https://a.local", "https://10.1.2.3", "https://[fd00::1]",
                       "https://[2002:1234::]", "http://a.b", A+"?", A+"/x", "wss://a.b"):
            with self.subTest(origin=origin), self.assertRaises(Denied):
                Authority([origin])
        for origin in (A, "http://localhost", "http://127.0.0.2", "http://192.168.0.1"):
            with self.assertRaises(Denied):
                Authority(local=[origin])
        for ip in ("127.1.2.3", "::", "::1", "10.0.1.1", "239.0.0.1", "ff02::2",
                   "100.64.0.1", "169.254.169.254", "::ffff:127.0.0.1"):
            self.assertFalse(public(ip))

    def test_compartments(self):
        auth = Authority([A, B, C], [D])
        pages = [auth.open(A) for _ in range(200)]
        self.assertEqual(len({p.arena for p in pages}), len(pages))
        self.assertEqual(len({p.surface for p in pages}), len(pages))
        for i in (0, 1, 199):
            self.assertEqual(auth.consume(auth.prepare(pages[i], A+"/content")), ALLOW)
        sess = pages[0]
        q = auth.prepare(sess, A)
        for src in (replace(sess, origin=B), replace(sess, surface=pages[1].surface),
                    replace(sess, epoch=0), replace(sess, arena=pages[1].arena),
                    replace(sess, tag=pages[1].tag), Authority([A]).open(A)):
            with self.assertRaises(Denied):
                auth.prepare(src, A)
        auth.close(sess)
        with self.assertRaises(Denied):
            auth.consume(q)
        with self.assertRaises(Denied):
            auth.close(sess)
        auth.live(pages[1])

    def test_context(self):
        auth = Authority([A, B, C], [D], [Rule.exact(A, B+"/v"), Rule.exact(A, B+"/v", FRAME),
                       Rule.exact(A, C+"/v", POST), Rule.exact(A, A+"/login", GET, True)])
        sess = auth.open(A)
        for dest in (B, C, B+"/v?more", B+"/v?", D, B+"/other"):
            q = auth.prepare(sess, dest)
            with self.assertRaises(Denied):
                auth.consume(q, auth.declared(q))
        for url, method, body, token, outcome in (
                (B+"/v", GET, b"", "", ALLOW | CORS | INTENT),
                (B+"/v", FRAME, b"", "", ALLOW | INTENT | OPAQUE),
                (C+"/v", POST, b"data", "", ALLOW | CORS | INTENT | PREFLIGHT),
                (A+"/login", GET, b"", "test-only", ALLOW | INTENT)):
            q = auth.prepare(sess, url, method, body=body, bearer=token)
            action = auth.declared(q)
            self.assertIsNotNone(action)
            self.assertNotIn("test-only", repr(q))
            self.assertEqual(auth.consume(q, action), outcome)
            with self.assertRaises(Denied):
                auth.consume(q, action)
        for t in (A, A+"/login?more", C+"/login", B+"/v"):
            q = auth.prepare(sess, t, bearer="test")
            with self.assertRaises(Denied):
                auth.consume(q, auth.declared(q))
        with self.assertRaises(Denied):
            auth.prepare(sess, A, bearer="test\r\n")
        with self.assertRaises(Denied):
            auth.prepare(sess, "https://other.example.org")
        self.assertEqual(auth.consume(auth.prepare(sess, B, NAVIGATE, page=False)), ALLOW | OPAQUE)
        with self.assertRaises(Denied):
            auth.consume(auth.prepare(sess, D, NAVIGATE, page=False))
        for method, url in ((SOCKET, A), (GET, "wss://example.org")):
            with self.assertRaises(Denied):
                auth.prepare(sess, url, method)

    def test_precise_intent(self):
        receipts = set()
        def take(surface, tag):
            if (surface, tag) in receipts:
                receipts.remove((surface, tag))
                return True
            return False
        auth = Authority([A, B], trusted_path=take)
        session = auth.open(A)
        q = auth.prepare(session, B+"/v?a", POST, body=b"data", bearer="test")
        q2 = auth.prepare(session, B+"/v?a", POST, body=b"data", bearer="test")
        with self.assertRaises(Denied):
            auth.confirm(q)
        receipts.add((session.surface, q.tag))
        proof = auth.confirm(q)
        with self.assertRaises(Denied):
            auth.confirm(q)
        for changed in (replace(q, target=parse_url(B+"/v?b")), replace(q, session=auth.open(A)),
                        replace(q, operation=GET), replace(q, flags=0), replace(q, body=b"other"),
                        replace(q, bearer="other"), replace(q, tag=q2.tag)):
            with self.assertRaises(Denied):
                auth.consume(changed, proof)
        with self.assertRaises(Denied):
            auth.consume(q2, replace(proof, id=q2.id))
        self.assertEqual(auth.consume(q, proof), ALLOW | CORS | INTENT | PREFLIGHT)

    def test_single_use(self):
        auth = Authority([A])
        request = auth.prepare(auth.open(A), A)
        def consume(_):
            try:
                return auth.consume(request)
            except Denied:
                return 0
        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(pool.map(consume, range(64))), ALLOW)
        self.assertEqual(gate().call("decision", b""), 0)
        self.assertEqual(gate().call("transfer", bytes(80)), 0)
        self.assertEqual(gate().call("readable", ALLOW | CORS, 1, 2, 1), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

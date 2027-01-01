"""Only in-process, loopback fixtures. No public name or service is contacted."""
import asyncio
from contextlib import contextmanager
import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
from pathlib import Path
import socket
from socketserver import BaseRequestHandler, TCPServer
import ssl
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from aioquic.asyncio import QuicConnectionProtocol, serve
from aioquic.h3.connection import H3_ALPN, H3Connection
from aioquic.h3.events import HeadersReceived
from aioquic.quic.configuration import QuicConfiguration
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from wsproto import ConnectionType, WSConnection, events as ws

from lumen_network import Broker
from lumen_origin import Authority, Denied, FRAME, GET, POST, Rule, SOCKET, parse_url
from lumen_transport import MAX_BODY, resolve
from prism_schema import Value
from test_identity import invoke

LOOP = "127.0.0.1"


def certificates(path):
    now = datetime.datetime.now(datetime.timezone.utc)
    issuer = ec.generate_private_key(ec.SECP256R1())
    root = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Lumen test fixture")])
    common = (x509.CertificateBuilder().issuer_name(root).not_valid_before(now-datetime.timedelta(days=1))
              .not_valid_after(now+datetime.timedelta(days=1)))
    ca_cert = (common.subject_name(root).public_key(issuer.public_key()).serial_number(1)
               .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
               .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, None, None),
                              critical=True)
               .add_extension(x509.SubjectKeyIdentifier.from_public_key(issuer.public_key()), critical=False)
               .sign(issuer, hashes.SHA256()))
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, LOOP)])
    cert = (common.subject_name(subject).public_key(key.public_key()).serial_number(2)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer.public_key()),
                           critical=False)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(LOOP))]),
                           critical=False).sign(issuer, hashes.SHA256()))
    pem = serialization.Encoding.PEM
    ca = ca_cert.public_bytes(pem)
    (path/"cert").write_bytes(cert.public_bytes(pem))
    (path/"key").write_bytes(key.private_bytes(pem, serialization.PrivateFormat.PKCS8,
                                               serialization.NoEncryption()))
    return ca


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle_one(self):
        data = self.rfile.read(int(self.headers.get("content-length", 0)))
        self.server.log.append((self.command, self.path, self.headers, data))
        options = self.command == "OPTIONS"
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/other")
            self.end_headers()
            return
        body = b"" if options else b"response: "+(data or self.path.encode())
        self.send_response(204 if options else 200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        if self.path != "/denied":
            self.send_header("Access-Control-Allow-Origin",
                             "*" if self.path == "/star" else self.headers.get("origin", "*"))
        if self.path == "/duplicate":
            self.send_header("Access-Control-Allow-Origin", "*")
        if self.path != "/missing":
            self.send_header("Access-Control-Allow-Credentials", "true")
        if options:
            self.send_header("Access-Control-Allow-Methods", "GET, POST")
            if self.path != "/bad-option":
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        if self.path == "/large":
            body = bytes(MAX_BODY+1)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_OPTIONS = do_POST = handle_one


class SocketSite(BaseRequestHandler):
    def handle(self):
        parser = WSConnection(ConnectionType.SERVER)
        self.request.settimeout(4)
        while packet := self.request.recv(4096):
            parser.receive_data(packet)
            for event in parser.events():
                if isinstance(event, ws.Request):
                    self.server.log.append((event.target, dict(event.extra_headers)))
                    self.request.sendall(parser.send(ws.AcceptConnection()))
                elif isinstance(event, ws.BytesMessage):
                    self.request.sendall(parser.send(ws.BytesMessage(data=b"echo "+event.data)))
                elif isinstance(event, ws.CloseConnection):
                    return


@contextmanager
def site(path=None, websocket=False, handler=Site):
    server = TCPServer((LOOP, 0), SocketSite) if websocket else ThreadingHTTPServer((LOOP, 0), handler)
    server.log = []
    with server:
        if path:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(path/"cert", path/"key")
            server.socket = ctx.wrap_socket(server.socket, server_side=True)
        thread = Thread(target=server.serve_forever, args=(0.025,), daemon=True)
        thread.start()
        try:
            yield ("https" if path else "http")+f"://{LOOP}:{server.server_address[1]}", server.log
        finally:
            server.shutdown()
            thread.join()


@contextmanager
def h3site(path):
    class QuicSite(QuicConnectionProtocol):
        def __init__(self, *args, **kw):
            super().__init__(*args, **kw)
            self.h3 = H3Connection(self._quic)

        def quic_event_received(self, event):
            for item in self.h3.handle_event(event):
                if isinstance(item, HeadersReceived):
                    hdr = dict(item.headers)
                    headers = [(b":status", b"200"), (b"content-type", b"text/plain")]
                    self.h3.send_headers(item.stream_id, headers)
                    self.h3.send_data(item.stream_id, b"h3 "+hdr[b":path"], end_stream=True)
                    self.transmit()

    config = QuicConfiguration(is_client=False, alpn_protocols=H3_ALPN)
    config.load_cert_chain(path/"cert", path/"key")
    loop = asyncio.new_event_loop()
    srv = loop.run_until_complete(serve(LOOP, 0, configuration=config, create_protocol=QuicSite))
    port = srv._transport.get_extra_info("sockname")[1]
    thread = Thread(target=loop.run_forever, daemon=True)
    thread.start()
    try:
        yield f"https://{LOOP}:{port}"
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join()
        srv.close()
        loop.run_until_complete(loop.shutdown_asyncgens())
        loop.close()


class Network(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))
        self.ca = certificates(self.path)

    def test_direct_and_shell(self):
        origin, log = self.enterContext(site())
        prefix = ("--local-origin", origin)
        self.assertEqual(invoke("prism", "fetch", origin, status=2), b"")
        self.assertEqual(invoke("prism", *prefix, "net-cap", "--origin=https://example.org", status=2), b"")
        self.assertEqual(invoke("prism", *prefix, "fetch", "https://example.org", status=2), b"")
        self.assertEqual(json.loads(invoke("prism", *prefix, "net-cap")),
                         {"origins": [{"origin": origin, "protocol": "http/1.1"}]})
        cmd = f'fetch [@net=api_grant] "{origin}/one"'
        self.assertEqual(invoke("vesh", *prefix, "-c", "try { "+cmd+" }", status=2), b"")
        self.assertEqual(log, [])
        self.assertEqual(invoke("vesh", *prefix, "-c", cmd), b"response: /one")
        self.assertEqual(invoke("prism", *prefix, "fetch", origin+"/path?p=42"), b"response: /path?p=42")
        self.assertEqual([row[1] for row in log], ["/one", "/path?p=42"])

    def test_limits(self):
        origin, log = self.enterContext(site())
        broker = Broker(Authority(local=[origin]))
        for name in ("/redirect", "/large"):
            with self.assertRaises(Denied):
                broker.fetch(origin+name)
        self.assertEqual([row[1] for row in log], ["/redirect", "/large"])
        with self.assertRaises(Denied):
            broker.fetch(origin, token=Value("test", secret=True))
        with self.assertRaises(Denied):
            broker.fetch(origin, token=Value("test"))
        self.assertEqual(len(log), 2)

    def test_dns(self):
        async def check():
            t = parse_url("https://example.org/")
            loop = asyncio.get_running_loop()
            def item(addr):
                return (socket.AF_INET, socket.SOCK_STREAM, 0, "", (addr, 443))
            with patch.object(loop, "getaddrinfo", return_value=[item("1.1.1.1"), item(LOOP)]):
                with self.assertRaises(Denied):
                    await resolve(t)
            with patch.object(loop, "getaddrinfo", return_value=[item("1.1.1.1")]) as lookup:
                self.assertEqual(await resolve(t), "1.1.1.1")
                lookup.assert_awaited_once_with("example.org.", 443, type=socket.SOCK_STREAM)
        asyncio.run(check())

    def test_tls_and_cors(self):
        a, _ = self.enterContext(site(self.path))
        b, log = self.enterContext(site(self.path))
        commands = (("/data", POST, True), ("/bad-option", POST, False),
                    ("/denied", GET, False), ("/duplicate", GET, False), ("/star", GET, True),
                    ("/star", GET, False), ("/missing", GET, True), ("/child", FRAME, False))
        policy = Authority(local=[a, b], rules=[Rule.exact(a, b+p, m, c) for p, m, c in commands])
        sess = policy.open(a)
        with self.assertRaises(Denied):
            Broker(policy).fetch(b)
        self.assertFalse(log)
        broker = Broker(policy, ca=self.ca)
        def ask(p, op=GET, body=b"", bearer=""):
            return policy.prepare(sess, b+p, op, body=body, bearer=bearer)
        result = broker.read(ask("/data", POST, b"hello", "test"))
        self.assertEqual((result.status, result.data, result.media), (200, b"response: hello", "text/html"))
        self.assertEqual([row[0] for row in log], ["OPTIONS", "POST"])
        self.assertNotIn("Authorization", log[0][2])
        self.assertEqual(log[1][2]["Authorization"], "Bearer test")
        self.assertEqual(log[1][2]["Origin"], a)
        for path, method, cred in commands[1:5]+commands[6:7]:
            with self.subTest(path=path), self.assertRaises(Denied):
                broker.read(ask(path, method, bearer="test" if cred else ""))
        self.assertEqual(broker.read(ask("/star")).status, 200)
        self.assertEqual([row[0] for row in log if row[1] == "/bad-option"], ["OPTIONS"])
        q = ask("/child", FRAME)
        with self.assertRaises(Denied):
            broker.read(q)
        child, result = broker.navigate(q)
        self.assertNotEqual(sess.arena, child.arena)
        self.assertEqual((child.origin, result.status), (b, 200))
        self.assertEqual(broker.fetch(a+"/docs"), b"response: /docs")

    def test_websocket(self):
        origin, log = self.enterContext(site(self.path, websocket=True))
        broker = Broker(Authority(local=[origin]), ca=self.ca)
        session = broker.policy.open(origin)
        q = broker.policy.prepare(session, origin.replace("https:", "wss:")+"/echo",
                                  SOCKET, body=b"hello")
        result = broker.read(q)
        self.assertEqual((result.status, result.data), (101, b"echo hello"))
        self.assertEqual(log[0][1][b"origin"].decode(), origin)
        with self.assertRaises(Denied):
            broker.read(q)

    def test_revoke_and_cancel(self):
        a, log = self.enterContext(site())
        b, other = self.enterContext(site())
        auth = Authority(local=[a, b], rules=[Rule.exact(a, b+"/v", POST)])
        src = auth.open(a)
        broker = Broker(auth)
        def cancel():
            raise InterruptedError()
        q = auth.prepare(src, a)
        with self.assertRaises(InterruptedError):
            broker.read(q, check=cancel)
        with self.assertRaises(Denied):
            broker.read(q)
        self.assertEqual(log, [])
        from lumen_transport import http1
        async def close_after_preflight(*args):
            result = await http1(*args)
            auth.close(src)
            return result
        with patch("lumen_transport.http1", close_after_preflight), self.assertRaises(Denied):
            broker.read(auth.prepare(src, b+"/v", POST, body=b"inside"))
        self.assertEqual([row[0] for row in other], ["OPTIONS"])

    def test_http3(self):
        origin = self.enterContext(h3site(self.path))
        broker = Broker(Authority(local=[origin]), h3=[origin], ca=self.ca)
        self.assertEqual(broker.fetch(origin+"/packet"), b"h3 /packet")


if __name__ == "__main__":
    unittest.main(verbosity=2)

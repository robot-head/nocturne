"""Broker tests use an ephemeral loopback server and private socket pairs."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import socket
import struct
import subprocess
from threading import Thread
import unittest

from broker_wire import Message, CHUNK, INSPECT, FETCH, NEXT, OK, DENIED, LIMIT
from guest_network import Link, connect, grant, requested
from lumen_network import Broker
from lumen_origin import Authority, Denied

ARTICLE = (b"<html><head><title>Evening &amp; star</title></head><body>"
           b"<h1>Over the valley</h1><p>Two <b>stars</b>.</p>"
           b"<img src='/never' alt='Horizon'><script>fetch('/never')</script>"
           b"<iframe src='/never'>Do not follow</iframe></body></html>")


@contextmanager
def fixture():
    calls = []

    class Origin(BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append(self.path)
            if self.path == "/large":
                data = b"B"*4097
            elif self.path == "/binary":
                data = bytes(range(256))*16
            elif self.path == "/empty":
                data = b""
            elif self.path == "/reader":
                data = ARTICLE
            else:
                data = b"evening star"
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Type", "text/html" if self.path == "/reader" else "application/octet-stream")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Origin) as server:
        work = Thread(target=server.serve_forever)
        work.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", calls
        finally:
            server.shutdown()
            work.join()


class Launch(unittest.TestCase):
    def test_normalization(self):
        self.assertIsNone(requested(None, None))
        self.assertEqual(requested(["https://NOCTURNE.invalid:443/"], None), "https://nocturne.invalid")
        self.assertEqual(requested(None, ["http://127.0.0.1:80/"]), "http://127.0.0.1")
        site = ["https://nocturne.invalid"]
        local = ["http://127.0.0.1:8000"]
        for public, loop in ((site, local), (site*2, None), (None, local*2), (local, None),
                             (None, site), ([], None), (None, [])):
            self.assertRaises((ValueError, PermissionError), requested, public, loop)

    def test_invalid_grants(self):
        tool = Path(__file__).resolve().parents[1]/"bin/nocturne"
        local = ["--local-origin", "http://127.0.0.1:8080"]
        secure = ["--net-origin", "https://nocturne.invalid"]
        for args in (["run", *secure, *local], ["run", *local, *local],
                     ["run", *secure, *secure], ["test", *local], ["build", *secure],
                     ["run", "--store", "missing", *secure],
                     ["run", "--net-origin", local[1]], ["run", "--local-origin", secure[1]],
                     ["run", "--net-origin", "http://nocturne.invalid"],
                     ["run", "--net-origin", "https://nocturne.invalid/path"]):
            with self.subTest(args=args):
                result = subprocess.run([tool, *args], stdin=subprocess.DEVNULL, timeout=20,
                                        capture_output=True)
                self.assertEqual(result.returncode, 2, result.stderr[-200:])
                self.assertIn(b"usage:", result.stderr)
                self.assertFalse(result.stdout)


class Client(unittest.TestCase):
    def setUp(self):
        self.site, self.calls = self.enterContext(fixture())
        self.link = grant(self.site, local=True)
        self.addCleanup(self.link.close)

    def exchange(self, query):
        result = self.link.handle(query.packet())
        return Message.read(result, reply=True, expected=query.serial)

    def start(self, serial, path):
        return self.exchange(Message(serial, FETCH, body=(self.site+path).encode()))

    def page(self, serial, start, total=4096):
        return self.exchange(Message(serial, NEXT, offset=start, total=total))

    def test_delivery(self):
        origin = self.site.encode()
        self.assertEqual(self.exchange(Message(1, INSPECT)),
                         Message(1, INSPECT, OK, origin, 0, len(origin)))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.start(2, "/").body, b"evening star")
        first = self.start(3, "/binary")
        self.assertEqual(first.total, 4096)
        parts = [first, *(self.page(3, pos) for pos in range(CHUNK, 4096, CHUNK))]
        self.assertEqual(b"".join(m.body for m in parts), bytes(range(256))*16)
        self.assertIsNone(self.link.pending)
        self.assertEqual(self.page(3, 3072).status, DENIED)
        self.assertEqual(self.start(4, "/empty"), Message(4, FETCH, OK))
        self.assertEqual(self.start(5, "/large"), Message(5, FETCH, LIMIT))
        self.assertEqual(self.calls, ["/", "/binary", "/empty", "/large"])

    def test_denials(self):
        for serial, url in enumerate((b"http://127.0.0.1:1/", b"http://[::1]/", b"data:,",
                                      b"\0", b"\xff", b"https://nocturne.invalid/",
                                      self.site.replace("http:", "ws:").encode()), 1):
            self.assertEqual(self.exchange(Message(serial, FETCH, body=url)),
                             Message(serial, FETCH, DENIED))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.start(8, "/binary").status, OK)
        self.assertEqual(self.page(8, 2048).status, DENIED)
        self.assertEqual(self.page(8, 1024).status, DENIED)
        self.assertEqual(self.start(8, "/").status, DENIED)
        self.assertEqual(self.start(9, "/binary").status, OK)
        self.assertEqual(self.page(9, 1024, 3000).status, DENIED)
        self.assertEqual(self.start(10, "/binary").status, OK)
        self.assertEqual(self.page(11, 1024).status, DENIED)
        self.assertEqual(self.calls, ["/binary"]*3)
        self.link.close()
        self.assertEqual(self.start(11, "/").status, DENIED)
        self.assertIsNone(self.link.pending)

    def test_policy(self):
        self.assertRaises(Denied, grant, self.site)
        self.assertRaises(Denied, grant, "https://nocturne.invalid", local=True)
        self.assertRaises(Denied, grant, "http://localhost", local=True)
        self.assertRaises(ValueError, Link, Broker(Authority()))
        self.assertRaises(ValueError, Link, Broker(Authority(local=[self.site, "http://[::1]"])))
        raw = Message(1, FETCH, body=self.site.encode()).packet()
        self.assertRaises(ValueError, self.link.handle, raw[:64]+b" "*len(self.site))
        self.assertEqual(self.link.last, 0)
        self.assertEqual(self.calls, [])

    def test_transport(self):
        for arch in ("riscv64", "aarch64", "x86_64"):
            link = grant(self.site, local=True)
            with connect(link, arch) as (args, (fd,)):
                self.assertNotIn(self.site, " ".join(args))
                self.assertIn(f"socket,id=broker,fd={fd}", args)
                self.assertEqual("addr=06.0" in args[-1], arch == "x86_64")
                self.assertEqual("virtio-mmio-bus.1" in args[-1], arch != "x86_64")
                with socket.socket(fileno=os.dup(fd)) as conn:
                    conn.settimeout(10)
                    packet = Message(1, FETCH, body=(self.site+"/").encode()).packet()
                    prefix = struct.pack(">I", len(packet))
                    conn.sendall(prefix+bytes(len(packet)))
                    for part in (prefix[:2], prefix[2:], packet[:9], packet[9:]):
                        conn.sendall(part)
                    n, = struct.unpack(">I", conn.recv(4, socket.MSG_WAITALL))
                    reply = Message.read(conn.recv(n, socket.MSG_WAITALL), reply=True)
                    self.assertEqual(reply.body, b"evening star")
                    conn.sendall(b"\xff"*4)
                    self.assertEqual(conn.recv(1), b"")
            self.assertTrue(link.closed.is_set())
        self.assertEqual(self.calls, ["/"]*3)


if __name__ == "__main__":
    unittest.main(verbosity=2)

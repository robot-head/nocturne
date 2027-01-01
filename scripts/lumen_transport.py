"""Bounded HTTP and single-message WebSocket exchange over pinned addresses."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
import ipaddress
import socket
import ssl

import h11
from wsproto import ConnectionType, WSConnection, events as ws
from wsproto.utilities import ProtocolError

from lumen_origin import Denied, MAX_BODY, loopback, public

HEADER_LIMIT = 64 << 10
TIMEOUT = 12


@dataclass(frozen=True)
class Response:
    status: int
    headers: tuple = field(repr=False)
    data: bytes = field(repr=False)

    def header(self, name):
        values = [v for k, v in self.headers if k == name]
        if len(values) > 1:
            raise Denied()
        return values[0] if values else ""


class Message:
    def __init__(self):
        self.status = None
        self.headers = []
        self.data = bytearray()

    def head(self, status, headers):
        if self.status is not None or not 200 <= status <= 599:
            raise Denied()
        self.status = status
        budget = HEADER_LIMIT
        for k, v in headers:
            budget -= len(k)+len(v)+4
            if (budget < 0 or len(self.headers) >= 128 or k.startswith(b":")
                    or b"\r" in v or b"\n" in v or b"\0" in v):
                raise Denied()
            self.headers.append((k.decode("ascii").lower(), v.decode("latin1").strip(" \t")))

    def add(self, data):
        if self.status is None or len(self.data)+len(data) > MAX_BODY:
            raise Denied()
        self.data.extend(data)

    def finish(self):
        if self.status is None:
            raise Denied()
        result = Response(self.status, tuple(self.headers), bytes(self.data))
        length = result.header("content-length")
        if (length and (not length.isascii() or not length.isdigit() or len(length) > 12
                        or int(length) != len(result.data))
                or result.header("content-encoding").lower() not in ("", "identity")):
            raise Denied()
        return result


async def resolve(t, datagram=False):
    """Resolve once per transaction. Pin this answer for preflight and data."""
    if loopback(t):
        return t.host
    try:
        values = [str(ipaddress.ip_address(t.host))]
    except ValueError:
        kind = socket.SOCK_DGRAM if datagram else socket.SOCK_STREAM
        # A trailing dot avoids applying a host's local DNS search domain.
        records = await asyncio.get_running_loop().getaddrinfo(t.host+".", t.port, type=kind)
        values = [v[4][0] for v in records]
    if not values or not all(public(v) for v in values):
        raise Denied()
    return values[0]


@asynccontextmanager
async def connection(t, ip, ca):
    context = None
    if t.secure:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        if ca:
            context.load_verify_locations(cadata=ca.decode("ascii"))
        else:
            context.load_default_certs()
        context.set_alpn_protocols(["http/1.1"])
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        sock.setblocking(False)
        await asyncio.get_running_loop().sock_connect(sock, (ip, t.port))
        reader, writer = await asyncio.open_connection(sock=sock, ssl=context,
                                                       server_hostname=t.host if t.secure else None)
    except BaseException:
        sock.close()
        raise
    try:
        yield reader, writer
    finally:
        writer.close()
        try:
            await asyncio.wait_for(writer.wait_closed(), 0.5)
        except (TimeoutError, OSError):
            writer.transport.abort()


async def http1(t, ip, method, headers, body, ca):
    parser = h11.Connection(h11.CLIENT, max_incomplete_event_size=HEADER_LIMIT)
    async with connection(t, ip, ca) as (reader, writer):
        meta = [(b"host", t.authority.encode()), (b"connection", b"close"), *headers]
        writer.write(parser.send(h11.Request(method=method.encode(), target=t.path.encode(), headers=meta)))
        if body:
            writer.write(parser.send(h11.Data(data=body)))
        writer.write(parser.send(h11.EndOfMessage()))
        await writer.drain()
        message = Message()
        while True:
            event = parser.next_event()
            if event is h11.NEED_DATA:
                parser.receive_data(await reader.read(16384))
            elif isinstance(event, h11.Response):
                message.head(event.status_code, event.headers)
            elif isinstance(event, h11.Data):
                message.add(event.data)
            elif isinstance(event, h11.EndOfMessage) and not event.headers:
                return message.finish()
            else:
                raise Denied()


async def websocket(t, ip, origin, body, ca):
    """One binary exchange per linear request. Never reconnect automatically."""
    parser = WSConnection(ConnectionType.CLIENT)
    async with connection(t, ip, ca) as (reader, writer):
        writer.write(parser.send(ws.Request(host=t.authority, target=t.path,
                                            extra_headers=[(b"origin", origin.encode())])))
        await writer.drain()
        data = bytearray()
        accepted = False
        incoming = HEADER_LIMIT + 2*MAX_BODY
        while True:
            packet = await reader.read(16384)
            incoming -= len(packet)
            if not packet or incoming < 0:
                raise Denied()
            parser.receive_data(packet)
            for event in parser.events():
                if isinstance(event, ws.AcceptConnection) and not accepted:
                    accepted = True
                    writer.write(parser.send(ws.BytesMessage(data=body)))
                elif isinstance(event, ws.Ping) and accepted:
                    writer.write(parser.send(event.response()))
                elif isinstance(event, (ws.BytesMessage, ws.TextMessage)) and accepted:
                    chunk = event.data.encode() if isinstance(event.data, str) else event.data
                    if len(data)+len(chunk) > MAX_BODY:
                        raise Denied()
                    data.extend(chunk)
                    if event.message_finished:
                        writer.write(parser.send(ws.CloseConnection(code=1000)))
                        await writer.drain()
                        return Response(101, (), bytes(data))
                else:
                    raise Denied()
                await writer.drain()


async def http3(t, ip, method, headers, body, ca):
    from aioquic.asyncio import QuicConnectionProtocol, connect
    from aioquic.h3.connection import H3Connection, H3_ALPN
    from aioquic.h3.events import DataReceived, HeadersReceived, PushPromiseReceived
    from aioquic.quic.configuration import QuicConfiguration
    from aioquic.quic.events import ConnectionTerminated, StreamReset

    if not t.secure:
        raise Denied()
    message = Message()
    future = asyncio.get_running_loop().create_future()

    class Protocol(QuicConnectionProtocol):
        def __init__(self, *args, **kw):
            super().__init__(*args, **kw)
            self.h3 = H3Connection(self._quic)
            self.stream = self._quic.get_next_available_stream_id()

        def request(self):
            fields = [(b":method", method.encode()), (b":scheme", b"https"),
                      (b":authority", t.authority.encode()), (b":path", t.path.encode()), *headers]
            self.h3.send_headers(self.stream, fields, end_stream=not body)
            if body:
                self.h3.send_data(self.stream, body, end_stream=True)
            self.transmit()

        def quic_event_received(self, event):
            if future.done():
                return
            try:
                if isinstance(event, (ConnectionTerminated, StreamReset)):
                    raise Denied()
                for item in self.h3.handle_event(event):
                    if isinstance(item, PushPromiseReceived):
                        raise Denied()
                    if not isinstance(item, (HeadersReceived, DataReceived)):
                        continue
                    if item.stream_id != self.stream:
                        raise Denied()
                    if isinstance(item, HeadersReceived):
                        if (item.is_trailers or not item.headers or item.headers[0][0] != b":status"
                                or len(item.headers[0][1]) != 3 or not item.headers[0][1].isdigit()):
                            raise Denied()
                        message.head(int(item.headers[0][1]), item.headers[1:])
                    else:
                        message.add(item.data)
                    if item.stream_ended:
                        future.set_result(message.finish())
                        return
            except (Denied, ValueError):
                future.set_exception(Denied())

    config = QuicConfiguration(is_client=True, alpn_protocols=H3_ALPN, server_name=t.host,
                               cadata=ca, verify_mode=ssl.CERT_REQUIRED, idle_timeout=TIMEOUT,
                               max_data=MAX_BODY+HEADER_LIMIT, max_stream_data=MAX_BODY+HEADER_LIMIT,
                               migrate_to_preferred_address=False)
    try:
        async with connect(ip, t.port, configuration=config, create_protocol=Protocol) as channel:
            channel.request()
            return await future
    finally:
        if future.done() and not future.cancelled():
            future.exception()
        future.cancel()


async def bounded(operation, check):
    check()
    worker = asyncio.create_task(operation())
    try:
        async with asyncio.timeout(TIMEOUT):
            while not worker.done():
                await asyncio.wait((worker,), timeout=0.05)
                check()
            return worker.result()
    except (OSError, h11.ProtocolError, ProtocolError, ValueError, EOFError):
        raise Denied() from None
    finally:
        if not worker.done():
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

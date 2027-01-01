"""A private Ethernet peer for one explicitly granted Nocturne guest."""
from contextlib import contextmanager
import socket
import struct
from threading import Event, Thread

from broker_wire import (Message, CHUNK, HEADER, PAGE, INSPECT, FETCH,
                         NEXT, OK, DENIED, LIMIT, UNAVAILABLE, codec)
from lumen_network import Broker
from lumen_origin import Authority, Denied, gate, parse_url
import rendezvous


def requested(public, local):
    """Normalize the same explicit origin option for signing and for launch."""
    if public is None and local is None:
        return None
    origins = public or local
    if not origins or len(origins) != 1 or (public is not None and local is not None):
        raise ValueError("a guest can receive exactly one origin")
    authority = Authority(origins) if public else Authority(local=origins)
    site, = authority.origins
    if len(site.encode("ascii")) > 256:
        raise ValueError("origin exceeds the guest protocol limit")
    return site


def grant(origin, *, local=False):
    """Construct exactly one grant. Only literal loopback may use HTTP."""
    authority = Authority(local=[origin]) if local else Authority([origin])
    return Link(Broker(authority))


class Link:
    """One outstanding body. Continuations cannot reopen an upstream request."""

    def __init__(self, broker):
        self.broker = broker
        origins = broker.inspect()["origins"]
        if len(origins) != 1:
            raise ValueError("a guest requires exactly one origin grant")
        self.origin = origins[0]["origin"]
        if len(self.origin.encode("ascii")) > 256:
            raise ValueError("origin exceeds the guest protocol limit")
        self.last = 0
        self.pending = None
        self.closed = Event()

    def _live(self):
        if self.closed.is_set():
            raise Denied()

    def close(self):
        self.closed.set()
        self.pending = None

    def _answer(self, query):
        self._live()
        serial, kind = query.serial, query.kind
        if kind == NEXT:
            held, self.pending = self.pending, None
            if held is None:
                raise Denied()
            start, body = held
            if serial != self.last or query.offset != start or query.total != len(body):
                raise Denied()
        else:
            if serial <= self.last:
                raise Denied()
            # Consume once even on failure. A later request retires the
            # previous response, even if the caller abandoned a fragment.
            self.last, self.pending = serial, None
            start = 0
            if kind == INSPECT:
                body = self.origin.encode("ascii")
            elif kind == FETCH:
                url = query.body.decode("ascii")
                target = parse_url(url)
                if target.origin != self.origin or target.websocket:
                    raise Denied()
                body = self.broker.fetch(url, check=self._live)
            else:
                raise Denied()
        self._live()
        if len(body) > PAGE:
            return Message(serial, kind, LIMIT)
        part = body[start:start+CHUNK]
        if start+len(part) < len(body):
            self.pending = start+len(part), body
        return Message(serial, kind, OK, part, start, len(body))

    def handle(self, raw):
        # Frames that fail wire validation never reach the broker.
        query = Message.read(raw)
        try:
            response = self._answer(query)
        except (Denied, UnicodeError):
            response = Message(query.serial, query.kind, DENIED)
        except (OSError, EOFError, ValueError):
            response = Message(query.serial, query.kind, UNAVAILABLE)
        return response.packet()


def _read(stream, size):
    data = bytearray()
    while len(data) < size:
        part = stream.recv(size-len(data))
        if not part:
            raise EOFError
        data.extend(part)
    return bytes(data)


def serve(peer, link):
    """QEMU socket framing over a connected Unix pair, with no listening port."""
    try:
        while not link.closed.is_set():
            size, = struct.unpack(">I", _read(peer, 4))
            # A malformed prefix cannot make the supervisor allocate an
            # arbitrary buffer. Close on framing errors, drop bad datagrams.
            if not HEADER <= size <= HEADER+CHUNK:
                break
            packet = _read(peer, size)
            try:
                reply = link.handle(packet)
            except ValueError:
                continue
            if not link.closed.is_set():
                peer.sendall(struct.pack(">I", len(reply))+reply)
    except (EOFError, OSError):
        pass
    finally:
        link.close()
        peer.close()


@contextmanager
def connect(link, arch, *, mmio_configured=False):
    if arch not in ("riscv64", "aarch64", "x86_64") or link.closed.is_set():
        raise ValueError("unavailable guest network")
    # No guest timeout includes a first-use compiler invocation.
    codec()
    gate()
    rendezvous.project(rendezvous.Protocol.ORIGIN)
    guest, peer = socket.socketpair()
    with guest, peer:
        fd = guest.fileno()
        args = ["-netdev", f"socket,id=broker,fd={fd}"]
        mac = "netdev=broker,mac=52:54:00:4e:43:01"
        if arch == "x86_64":
            args += ["-device", "virtio-net-pci,"+mac+",disable-legacy=on,addr=06.0"]
        else:
            if not mmio_configured:
                args += ["-global", "virtio-mmio.force-legacy=false"]
            args += ["-device", "virtio-net-device,"+mac+",bus=virtio-mmio-bus.1"]
        worker = Thread(target=serve, args=(peer, link), name="nocturne-broker")
        worker.start()
        try:
            yield args, (fd,)
        finally:
            link.close()
            try:
                guest.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            worker.join()

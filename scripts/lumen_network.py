"""NetworkBroker exposes data only after Chorus, CORS and liveness checks."""
import asyncio
from dataclasses import dataclass, field
from hashlib import sha256

from lumen_origin import (CORS, FRAME, GET, NAVIGATE, OPAQUE, POST, PREFLIGHT,
                          SOCKET, Authority, Denied, Rule, gate, parse_url)
import lumen_transport as transport
import rendezvous


def _allow(q, result, plan):
    source = result.header("access-control-allow-origin")
    mode = 1 if source == q.session.origin else 2 if source == "*" else 0
    approved = result.header("access-control-allow-credentials") == "true"
    if not gate().call("readable", plan, int(bool(q.bearer)), mode, int(approved)):
        raise Denied()


def _preflight(q, result, plan, method, names):
    _allow(q, result, plan)
    methods = {s.strip() for s in result.header("access-control-allow-methods").split(",")}
    fields = {s.strip().lower() for s in result.header("access-control-allow-headers").split(",")}
    if not 200 <= result.status < 300 or method not in methods or not names <= fields:
        raise Denied()


def _frame_sources(policy, origin, names):
    directives = {}
    for part in policy.split(";"):
        words = part.split()
        if words:
            directives.setdefault(words[0].lower(), words[1:])
    for key in names:
        if key in directives:
            allow = set()
            for word in directives[key]:
                if word == "*":
                    return None
                if word == "'self'":
                    allow.add(origin)
                elif word.startswith(("https://", "http://")):
                    allow.add(parse_url(word, origin=True).origin)
            return frozenset(allow)
    return None


def _frame_policy(q, reply, ancestors):
    policy = reply.header("content-security-policy")
    target = q.target.origin
    if q.operation == FRAME:
        parents = {q.session.origin, *ancestors}
        directive = reply.header("x-frame-options").upper()
        if directive and (directive != "SAMEORIGIN" or parents != {target}):
            raise Denied()
        allowed = _frame_sources(policy, target, ("frame-ancestors",))
        if allowed is not None and not parents <= allowed:
            raise Denied()
    return _frame_sources(policy, target, ("frame-src", "child-src", "default-src"))


def _id(data):
    return int.from_bytes(sha256(data).digest()[:8], "little") or 1


@dataclass(frozen=True)
class Resource:
    status: int
    media: str
    data: bytes = field(repr=False)
    frames: frozenset | None = None


class Broker:
    def __init__(self, authority, *, h3=(), ca=None):
        self.policy = authority
        self._quic = {parse_url(u, origin=True).origin for u in h3}
        if any(u not in authority.origins or not parse_url(u).secure for u in self._quic):
            raise Denied()
        self._ca = ca

    def inspect(self, origin=None):
        if origin is None:
            sites = self.policy.origins
        else:
            site = parse_url(origin, origin=True).origin
            if site not in self.policy.origins:
                raise Denied()
            sites = (site,)
        return {"origins": [{"origin": s, "protocol": "h3" if s in self._quic else "http/1.1"}
                            for s in sites]}

    async def _exchange(self, q, plan):
        t = q.target
        quic = t.origin in self._quic and q.operation != SOCKET
        ip = await transport.resolve(t, quic)
        self.policy.live(q.session)
        if q.operation == SOCKET:
            return await transport.websocket(t, ip, q.session.origin, q.body, self._ca)
        send = transport.http3 if quic else transport.http1
        method = "POST" if q.operation == POST else "GET"
        origin = (b"origin", q.session.origin.encode())
        headers = [(b"accept-encoding", b"identity")]
        if plan & CORS or q.operation == POST:
            headers.append(origin)
        names = set()
        if q.operation == POST:
            names.add("content-type")
            headers.extend([(b"content-type", b"application/octet-stream"),
                            (b"content-length", str(len(q.body)).encode())])
        if q.bearer:
            names.add("authorization")
            headers.append((b"authorization", b"Bearer "+q.bearer.encode()))
        if plan & PREFLIGHT:
            options = [origin, (b"access-control-request-method", method.encode()),
                       (b"access-control-request-headers", ", ".join(sorted(names)).encode())]
            reply = await send(t, ip, "OPTIONS", options, b"", self._ca)
            _preflight(q, reply, plan, method, names)
            self.policy.live(q.session)
        reply = await send(t, ip, method, headers, q.body, self._ca)
        if not 200 <= reply.status < 300:
            raise Denied()
        if not plan & OPAQUE:
            _allow(q, reply, plan)
        elif q.operation not in (NAVIGATE, FRAME):
            raise Denied()
        return reply

    def _run(self, q, action, check, ancestors=()):
        plan = self.policy.consume(q, self.policy.declared(q) if action is None else action)
        protocol = rendezvous.Protocol.ORIGIN
        rendezvous.project(protocol)
        request = _id(q.tag)
        # Complete the projected permission exchange before transport.
        rendezvous.complete(protocol, q.session.surface, request, request, q.id)
        reply = asyncio.run(transport.bounded(lambda: self._exchange(q, plan), check))
        self.policy.live(q.session)
        response = _id(q.tag + reply.status.to_bytes(2, "little") + reply.data)
        rendezvous.complete(protocol, q.session.surface, q.id, q.id, response)
        media = reply.header("content-type").split(";", 1)[0].strip().lower()
        frames = _frame_policy(q, reply, ancestors) if q.operation in (NAVIGATE, FRAME) else None
        return Resource(reply.status, media, reply.data, frames)

    def read(self, q, *, action=None, check=lambda: None):
        if q.operation not in (GET, POST, SOCKET):
            raise Denied()
        return self._run(q, action, check)

    def navigate(self, q, *, action=None, check=lambda: None, ancestors=()):
        """Only the supervisor receives a new surface and its private body."""
        if q.operation not in (NAVIGATE, FRAME):
            raise Denied()
        result = self._run(q, action, check, ancestors)
        return self.policy.open(q.target.url), result

    def fetch(self, address, *, token=None, check=lambda: None):
        bearer = ""
        if token is not None:
            if not token.secret:
                raise Denied()
            bearer = token.data
        session = self.policy.open(address)
        try:
            q = self.policy.prepare(session, address, bearer=bearer, page=False)
            return self.read(q, check=check).data
        finally:
            self.policy.close(session)


def bind(args, *, trusted_path=None):
    def grants(key):
        return getattr(args, key, None) or ()
    rules = []
    for url in grants("credential_url"):
        rules.append(Rule.exact(parse_url(url).origin, url, credential=True))
    for pair in grants("allow_frame"):
        rules.append(Rule.exact(*pair, operation=FRAME))
    for pair in grants("allow_action"):
        rules.append(Rule.exact(*pair, operation=NAVIGATE))
    policy = Authority(grants("net_origin"), grants("local_origin"), rules, trusted_path=trusted_path)
    return Broker(policy, h3=grants("http3"))

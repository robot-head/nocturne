"""The trusted origin table. Only immutable request messages cross from page code."""
from dataclasses import dataclass, field
from functools import lru_cache
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
from struct import pack
from threading import RLock
from urllib.parse import urlsplit

import local_library

GET, POST, SOCKET, NAVIGATE, FRAME = range(1, 6)
TAINTED, DYNAMIC, CREDENTIAL, NON_SIMPLE = 1, 2, 4, 8
ALLOW, CORS, PREFLIGHT, INTENT, OPAQUE = 1, 2, 4, 8, 16
MAX_BODY = 4 << 20
MAX_ADDRESS = 8192
MAX_ACTIVE = 4096
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
BEARER = re.compile(r"[a-zA-Z0-9._~+/-]{1,4096}={0,2}")


class Denied(PermissionError):
    def __init__(self):
        super().__init__("request outside origin policy")


@lru_cache(maxsize=1)
def gate():
    return local_library.load("lumen/gate", "lumen", {
        "decision": ("words",), "readable": ("u64",)*4, "transfer": ("words",),
    }, ("lumen/origin", "lumen/capsule"))


@dataclass(frozen=True)
class Target:
    scheme: str
    host: str
    port: int
    path: str = field(repr=False)
    websocket: bool = False

    @property
    def authority(self):
        name = f"[{self.host}]" if ":" in self.host else self.host
        return name if self.port == (443 if self.secure else 80) else f"{name}:{self.port}"

    @property
    def secure(self):
        return self.scheme == "https"

    @property
    def origin(self):
        return f"{self.scheme}://{self.authority}"

    @property
    def url(self):
        scheme = ("wss" if self.secure else "ws") if self.websocket else self.scheme
        return f"{scheme}://{self.authority}{self.path}"


def parse_url(address, *, origin=False):
    """A conservative ASCII URI subset. No parser repair or secondary resolution."""
    if (type(address) is not str or not 1 <= len(address) <= MAX_ADDRESS
            or not address.isascii() or re.search(r'[\x00-\x20\x7f\\#"<>{}^|]', address)
            or re.search(r"%(?![0-9a-fA-F]{2})", address)):
        raise Denied()
    try:
        parts = urlsplit(address)
        scheme = {"http": "http", "https": "https", "ws": "http", "wss": "https"}[parts.scheme]
        socket = parts.scheme in ("ws", "wss")
        host, port = parts.hostname, parts.port
    except (ValueError, KeyError):
        raise Denied() from None
    if (not host or len(host) > 253 or "@" in parts.netloc or "%" in parts.netloc
            or parts.netloc.endswith(":") or port == 0
            or origin and (socket or parts.path not in ("", "/") or "?" in address)):
        raise Denied()
    if ":" in host:
        try:
            literal = ipaddress.IPv6Address(host)
        except ValueError:
            raise Denied() from None
        if (parts.netloc.lower().split("]")[0] != "["+host or literal.ipv4_mapped
                or not re.fullmatch(r"\[[0-9a-fA-F:.]+\](?::[0-9]+)?", parts.netloc)):
            raise Denied()
        host = str(literal)
    else:
        if "[" in parts.netloc or not all(LABEL.fullmatch(x) for x in host.split(".")):
            raise Denied()
        # Avoid historical inet_aton spellings and ambiguous numeric TLDs.
        if re.fullmatch(r"(?:[0-9]+|0x[0-9a-f]*)", host.rsplit(".", 1)[-1]):
            try:
                host = str(ipaddress.IPv4Address(host))
            except ValueError:
                raise Denied() from None
    path = (parts.path or "/")+("?" + parts.query if "?" in address else "")
    return Target(scheme, host, port or (443 if scheme == "https" else 80), path, socket)


def loopback(target):
    return target.host in ("127.0.0.1", "::1")


def public(address):
    ip = ipaddress.ip_address(address)
    return (ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_unspecified
                                 or ip.is_loopback or ip.is_link_local)
            and (ip.version != 6 or not (ip.ipv4_mapped or ip.sixtofour or ip.teredo
                                         or ip.is_site_local or ip.scope_id)))


def public_host(target):
    try:
        ipaddress.ip_address(target.host)
    except ValueError:
        return "." in target.host and target.host.split(".")[-1] not in {"local", "localhost"}
    return public(target.host)


@dataclass(frozen=True)
class Session:
    origin: str
    epoch: int
    surface: int
    arena: int
    tag: bytes = field(repr=False)


@dataclass(frozen=True)
class Request:
    session: Session
    target: Target
    operation: int
    flags: int
    id: int
    body: bytes = field(repr=False)
    bearer: str = field(repr=False)
    tag: bytes = field(repr=False)


@dataclass(frozen=True)
class Action:
    """Single request, including the body and the precise credential."""
    id: int
    tag: bytes = field(repr=False)


@dataclass(frozen=True)
class Rule:
    source: str
    destination: str
    operation: int
    credential: bool = False

    @classmethod
    def exact(cls, source, url, operation=GET, credential=False):
        return cls(parse_url(source, origin=True).origin, parse_url(url).url, operation, credential)


class Authority:
    """Supervisor-owned mints. Callers receive no ambient network or DNS method."""

    def __init__(self, origins=(), local=(), rules=(), *, trusted_path=None):
        self._trusted_path = trusted_path
        self._secret = secrets.token_bytes(32)
        self._lock = RLock()
        self._active = {}
        self._pending = {}
        self._hosts = {}
        self._serial = 0
        self._epoch = secrets.randbelow((1 << 64)-1)+1
        self._policy = set()
        for grant in origins:
            t = parse_url(grant, origin=True)
            if not t.secure or not public_host(t):
                raise Denied()
            self._policy.add(t.origin)
        for grant in local:
            t = parse_url(grant, origin=True)
            if not loopback(t):
                raise Denied()
            self._policy.add(t.origin)
        self.origins = tuple(sorted(self._policy))
        self._rules = frozenset(rules)
        for rule in self._rules:
            t = parse_url(rule.destination)
            if (rule.source not in self._policy or t.origin not in self._policy
                    or rule.credential and not t.secure
                    or rule.operation not in (GET, POST, NAVIGATE, SOCKET, FRAME)
                    or (rule.operation == SOCKET) != t.websocket
                    or t.url != rule.destination):
                raise Denied()

    def _next(self):
        if self._serial == (1 << 64)-1:
            raise Denied()
        self._serial += 1
        return self._serial

    def _mac(self, purpose, *data):
        record = json.dumps([purpose, *data], separators=(",", ":")).encode("ascii")
        return hmac.digest(self._secret, record, "sha256")

    def _tuple(self, target):
        host = self._hosts.setdefault(target.host, len(self._hosts)+1)
        return (2 if target.secure else 1, host, target.port, self._epoch)

    def _source(self, session):
        known = self._active.get(session.surface)
        if (known is None or not hmac.compare_digest(known.tag, session.tag)
                or session != known):
            raise Denied()
        return self._tuple(parse_url(session.origin, origin=True))

    def open(self, address):
        """Trusted top-level navigation or the approved child of an opaque load."""
        target = parse_url(address)
        with self._lock:
            if target.websocket or target.origin not in self._policy or len(self._active) >= MAX_ACTIVE:
                raise Denied()
            surface, arena = self._next(), self._next()
            site = self._tuple(target)
            restored = gate().call("transfer", pack("<11Q", *site, surface, arena, *site, surface))
            if restored != arena:
                raise Denied()
            tag = self._mac("session", target.origin, self._epoch, surface, arena)
            s = Session(target.origin, self._epoch, surface, arena, tag)
            self._active[surface] = s
            return s

    def close(self, session):
        with self._lock:
            self._source(session)
            del self._active[session.surface]
            for key in [k for k, v in self._pending.items() if v[0] == session.surface]:
                del self._pending[key]

    def live(self, session):
        with self._lock:
            self._source(session)

    def _bind(self, session, target, operation, flags, number, body, bearer):
        return self._mac("request", session.tag.hex(), target.url, operation, flags, number,
                         hashlib.sha256(body).hexdigest(), bearer)

    def prepare(self, session, address, operation=GET, *, body=b"", bearer="", page=True):
        """'page=False' is reserved for the trusted shell and address bar."""
        t = parse_url(address)
        if (operation not in (GET, POST, SOCKET, FRAME, NAVIGATE)
                or t.websocket != (operation == SOCKET)
                or type(body) is not bytes or len(body) > MAX_BODY
                or body and operation not in (POST, SOCKET)
                or type(bearer) is not str
                or bearer and (operation not in (GET, POST) or not BEARER.fullmatch(bearer))):
            raise Denied()
        with self._lock:
            self._source(session)
            if t.origin not in self._policy or len(self._pending) >= MAX_ACTIVE:
                raise Denied()
            flags = TAINTED if page else 0
            if "?" in t.path or body:
                flags |= DYNAMIC
            if operation == POST:
                flags |= NON_SIMPLE  # application/octet-stream
            if bearer:
                flags |= CREDENTIAL
            number = self._next()
            tag = self._bind(session, t, operation, flags, number, body, bearer)
            self._pending[number] = (session.surface, tag)
            return Request(session, t, operation, flags, number, body, bearer, tag)

    def _authentic(self, q):
        self._source(q.session)
        record = self._pending.get(q.id)
        if (record is None or not hmac.compare_digest(record[1], q.tag)
                or not hmac.compare_digest(q.tag, self._bind(q.session, q.target, q.operation,
                                                             q.flags, q.id, q.body, q.bearer))
                or q.target != parse_url(q.target.url)):
            raise Denied()

    def discard(self, q):
        with self._lock:
            self._authentic(q)
            del self._pending[q.id]

    def _action(self, q):
        return Action(q.id, self._mac("action", q.tag.hex()))

    def declared(self, q):
        with self._lock:
            self._authentic(q)
            rule = Rule(q.session.origin, q.target.url, q.operation, bool(q.bearer))
            return self._action(q) if rule in self._rules else None

    def confirm(self, q):
        """The desktop supplies the verifier. It consumes a physical receipt."""
        with self._lock:
            self._authentic(q)
            if self._trusted_path is None or not self._trusted_path(q.session.surface, q.tag):
                raise Denied()
            return self._action(q)

    def consume(self, q, action=None):
        with self._lock:
            self._authentic(q)
            del self._pending[q.id]
            source, dest = self._source(q.session), self._tuple(q.target)
            signed = (*source, *dest, q.id)
            intent = (0,)*9
            if action is not None:
                if action.id != q.id or not hmac.compare_digest(action.tag, self._action(q).tag):
                    raise Denied()
                intent = signed
            fields = pack("<29Q", *source, *dest, q.operation, q.flags, q.id, *signed, *intent)
            plan = gate().call("decision", fields)
            if not plan & ALLOW:
                raise Denied()
            return plan

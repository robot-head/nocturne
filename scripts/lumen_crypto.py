"""Origin-bound WebCrypto subset using the host cryptography provider."""
from dataclasses import dataclass
from functools import lru_cache
from secrets import token_bytes
from struct import pack
from threading import RLock

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import mldsa, mlkem
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

import local_library
from lumen_origin import Denied, MAX_BODY, loopback, parse_url


AES, SIGN, KEM = "AES-GCM", "ML-DSA-65", "ML-KEM-768"
ALGORITHMS = {AES: 1, SIGN: 2, KEM: 3}
ENCRYPT, DECRYPT, SIGNING, VERIFY, WRAP, UNWRAP, PUBLIC = (1 << i for i in range(7))
LIMIT = 128
DOMAIN = b"Nocturne/Lumen/WebCrypto/v1"


@lru_cache(maxsize=1)
def gate():
    return local_library.load("lumen/crypto", "webcrypto", {"authorize": ("words",)})


def _bytes(value, maximum=MAX_BODY):
    if type(value) is not bytes or len(value) > maximum:
        raise Denied()
    return value


def _derive(secret, capsule):
    return AESGCM(HKDF(hashes.SHA256(), 32, salt=capsule, info=DOMAIN).derive(secret))


@dataclass(frozen=True, repr=False, slots=True)
class Key:
    index: int
    tag: bytes

    def __repr__(self):
        return "CryptoKey([redacted])"

    def __reduce__(self):
        raise TypeError("key handles cannot be serialized")


@dataclass(repr=False)
class Entry:
    epoch: int
    surface: int
    suite: int
    usages: int
    tag: bytes
    provider: object
    public: object


class SubtleCrypto:
    """One bounded key table per window. Only public keys are exportable."""
    def __init__(self, authority, session):
        self._authority, self._session = authority, session
        self._lock = RLock()
        self._keys = {}
        self._serial = 0
        self._closed = False

    def close(self):
        with self._lock:
            self._closed = True
            self._keys.clear()

    def _live(self):
        if self._closed:
            raise Denied()
        self._authority.live(self._session)
        host = parse_url(self._session.origin, origin=True)
        if not host.secure and not loopback(host):
            raise Denied()
        return self._session

    def _put(self, algorithm, usages, provider, public=None):
        s = self._live()
        if len(self._keys) >= LIMIT:
            raise Denied()
        tag = token_bytes(16)
        if tag == bytes(16):
            raise Denied()
        self._serial += 1
        self._keys[self._serial] = Entry(s.epoch, s.surface, ALGORITHMS[algorithm], usages,
                                         tag, provider, public)
        return Key(self._serial, tag)

    def _get(self, key, op):
        s = self._live()
        if (type(key) is not Key or type(key.index) is not int or type(key.tag) is not bytes
                or len(key.tag) != 16 or key.index not in self._keys):
            raise Denied()
        entry = self._keys[key.index]
        row = pack("<7Q", s.epoch, s.surface, entry.epoch, entry.surface, entry.suite,
                   entry.usages, op)+entry.tag+key.tag
        if gate().call("authorize", row) != op:
            raise Denied()
        return entry

    def destroy(self, key):
        with self._lock:
            if type(key) is not Key or type(key.index) is not int or key.index not in self._keys:
                raise Denied()
            uses = self._keys[key.index].usages
            self._get(key, uses & -uses)
            del self._keys[key.index]

    def generate(self, algorithm):
        with self._lock:
            self._live()
            if algorithm == AES:
                return self._put(AES, ENCRYPT | DECRYPT, AESGCM(AESGCM.generate_key(256)))
            if algorithm == SIGN:
                key = mldsa.MLDSA65PrivateKey.generate()
                return self._put(SIGN, SIGNING | VERIFY | PUBLIC, key, key.public_key())
            if algorithm == KEM:
                key = mlkem.MLKEM768PrivateKey.generate()
                return self._put(KEM, WRAP | UNWRAP | PUBLIC, key, key.public_key())
            raise Denied()

    def export_public(self, key):
        with self._lock:
            return self._get(key, PUBLIC).public.public_bytes_raw()

    def import_public(self, algorithm, data):
        with self._lock:
            self._live()
            try:
                if algorithm == SIGN:
                    key = mldsa.MLDSA65PublicKey.from_public_bytes(_bytes(data, 1952))
                    return self._put(SIGN, VERIFY | PUBLIC, None, key)
                if algorithm == KEM:
                    key = mlkem.MLKEM768PublicKey.from_public_bytes(_bytes(data, 1184))
                    return self._put(KEM, WRAP | PUBLIC, None, key)
            except ValueError:
                pass
            raise Denied()

    def sign(self, key, message):
        with self._lock:
            return self._get(key, SIGNING).provider.sign(_bytes(message), context=DOMAIN)

    def verify(self, key, signature, message):
        with self._lock:
            verifier = self._get(key, VERIFY).public
            try:
                verifier.verify(_bytes(signature, 3309), _bytes(message), context=DOMAIN)
            except (ValueError, InvalidSignature):
                return False
            return True

    def encapsulate(self, key):
        """The sender receives an encrypt-only AES key and a public capsule."""
        with self._lock:
            secret, data = self._get(key, WRAP).public.encapsulate()
            return self._put(AES, ENCRYPT, _derive(secret, data)), data

    def decapsulate(self, key, data):
        with self._lock:
            provider = self._get(key, UNWRAP).provider
            if len(_bytes(data, 1088)) != 1088:
                raise Denied()
            secret = provider.decapsulate(data)
            return self._put(AES, DECRYPT, _derive(secret, data))

    def encrypt(self, key, plain, aad=b""):
        with self._lock:
            provider = self._get(key, ENCRYPT).provider
            nonce = token_bytes(12)
            return nonce+provider.encrypt(nonce, _bytes(plain), _bytes(aad))

    def decrypt(self, key, blob, aad=b""):
        with self._lock:
            provider = self._get(key, DECRYPT).provider
            if len(_bytes(blob, MAX_BODY+28)) < 28:
                raise Denied()
            try:
                return provider.decrypt(blob[:12], blob[12:], _bytes(aad))
            except InvalidTag:
                raise Denied() from None

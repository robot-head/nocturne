"""One-shot NVLT key broker. The parent passes a pinned directory fd and one request."""
import hashlib
import hmac
import os
import re
import secrets
import stat
import struct
import sys

from blake3 import blake3

HEADER = struct.Struct("<4sBBHQ32s")
REQUEST = struct.Struct("<BHQ")
ACTIONS = ("create", "import", "public", "sign", "check", "seal", "open")
NEED_INPUT = {"import", "sign", "check", "seal", "open"}
LIMIT = 64 << 20
SIGNATURE, ENCAPSULATION, NONCE, TAG = 3309, 1088, 12, 16
PUBLIC_SIGN, PUBLIC_KEM = 1952, 1184
BUNDLE = 4+PUBLIC_SIGN+PUBLIC_KEM
CONTEXT = b"Nocturne/NVLT/sign/v1"
MAX_IDENTITIES = 64


def valid_name(label):
    return bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,62}", label))


def identifier(bundle):
    return blake3(b"Nocturne/KeyId/v1\0"+bundle).digest()


def put(fd, label, payload):
    # Link an already durable inode without ever replacing a live key.
    temp = ".new-"+secrets.token_hex(16)
    handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    try:
        with os.fdopen(handle, "wb") as key:
            key.write(payload)
            key.flush()
            os.fsync(key.fileno())
        os.link(temp, label, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
    finally:
        os.unlink(temp, dir_fd=fd)
    os.fsync(fd)


def get(fd, label):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(label, flags, dir_fd=fd), "rb") as key:
        info = os.fstat(key.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or
                info.st_mode & 0o077 or info.st_nlink != 1):
            raise PermissionError()
        return key.read(BUNDLE+1)


def parse_public(bundle):
    from cryptography.hazmat.primitives.asymmetric import mldsa, mlkem
    if len(bundle) != BUNDLE or bundle[:4] != b"NPB1":
        raise ValueError()
    return (mldsa.MLDSA65PublicKey.from_public_bytes(bundle[4:4+PUBLIC_SIGN]),
            mlkem.MLKEM768PublicKey.from_public_bytes(bundle[4+PUBLIC_SIGN:]))


def public_keys(sign, kem):
    return b"NPB1"+sign.public_bytes_raw()+kem.public_bytes_raw()


def cipher(secret, associated):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    salt = hashlib.sha256(associated).digest()
    key = HKDF(hashes.SHA256(), 32, salt, b"Nocturne/NVLT/seal/v1").derive(secret)
    return ChaCha20Poly1305(key)


def open_header(blob, identity, suite, extra):
    header = blob[:HEADER.size]
    magic, revision, kind, reserved, size, key = HEADER.unpack(header)
    if ((magic, revision, kind, reserved) != (b"NVLT", 1, suite, 0) or
            size > LIMIT or len(blob) != HEADER.size+extra+size or
            not hmac.compare_digest(identity, key)):
        raise ValueError()
    return header, blob[HEADER.size:]


def verified(public, blob):
    verifier, _ = parse_public(public)
    header, body = open_header(blob, identifier(public), 1, SIGNATURE)
    message = body[SIGNATURE:]
    verifier.verify(body[:SIGNATURE], header+message, context=CONTEXT)
    return message


def execute(fd, action, name, data):
    from cryptography.hazmat.primitives.asymmetric import mldsa, mlkem
    info = os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise PermissionError()
    if (action not in ACTIONS or not valid_name(name) or
            action not in NEED_INPUT and data or len(data) > LIMIT+HEADER.size+SIGNATURE):
        raise ValueError()
    label = name+".nvk"
    if action == "create":
        sign_key = mldsa.MLDSA65PrivateKey.generate()
        kem_key = mlkem.MLKEM768PrivateKey.generate()
        put(fd, label, b"NVK1"+sign_key.private_bytes_raw()+kem_key.private_bytes_raw())
        return identifier(public_keys(sign_key.public_key(), kem_key.public_key()))
    if action == "import":
        parse_public(data)
        put(fd, label, data)
        return identifier(data)
    private_sign = private_kem = None
    stored = get(fd, label)
    if stored[:4] == b"NVK1" and len(stored) == 100:
        private_sign = mldsa.MLDSA65PrivateKey.from_seed_bytes(stored[4:36])
        private_kem = mlkem.MLKEM768PrivateKey.from_seed_bytes(stored[36:])
        public = public_keys(private_sign.public_key(), private_kem.public_key())
    else:
        public = stored
    _, recipient = parse_public(public)
    key = identifier(public)
    if action == "public":
        return public
    if action == "check":
        return verified(public, data)
    if action == "open" and private_kem:
        header, body = open_header(data, key, 2, ENCAPSULATION+NONCE+TAG)
        encapsulated = body[:ENCAPSULATION]
        nonce = body[ENCAPSULATION:ENCAPSULATION+NONCE]
        secret = private_kem.decapsulate(encapsulated)
        aad = header+encapsulated
        return cipher(secret, aad).decrypt(nonce, body[ENCAPSULATION+NONCE:], aad)
    if len(data) > LIMIT:
        raise ValueError()
    if action == "sign" and private_sign:
        header = HEADER.pack(b"NVLT", 1, 1, 0, len(data), key)
        return header+private_sign.sign(header+data, context=CONTEXT)+data
    if action == "seal":
        header = HEADER.pack(b"NVLT", 1, 2, 0, len(data), key)
        secret, encapsulated = recipient.encapsulate()
        nonce = secrets.token_bytes(NONCE)
        aad = header+encapsulated
        return aad+nonce+cipher(secret, aad).encrypt(nonce, data, aad)
    raise PermissionError()


def identities(fd):
    """Only public identifiers leave the provider. No paths or key labels."""
    info = os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise PermissionError()
    labels = []
    with os.scandir(fd) as entries:
        for index, entry in enumerate(entries):
            if index >= 1024:
                raise ValueError()
            if entry.name.endswith(".nvk") and valid_name(entry.name[:-4]):
                if len(labels) >= MAX_IDENTITIES:
                    raise ValueError()
                labels.append(entry.name[:-4])
    public = {identifier(execute(fd, "public", name, b"")) for name in labels}
    return b"".join(sorted(public))


def main():
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    fd = int(sys.argv[1])
    if sys.argv[2:] == ["--identities"]:
        sys.stdout.buffer.write(identities(fd))
        return
    stream = sys.stdin.buffer
    code, n, length = REQUEST.unpack(stream.read(REQUEST.size))
    if code >= len(ACTIONS) or n > 63 or length > LIMIT+HEADER.size+SIGNATURE:
        raise ValueError()
    name = stream.read(n).decode("ascii")
    data = stream.read(length+1)
    if len(data) != length:
        raise ValueError()
    sys.stdout.buffer.write(execute(fd, ACTIONS[code], name, data))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(1)

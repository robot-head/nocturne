"""The shell sees only a keyring grant, public data and checked NVLT envelopes."""
from functools import lru_cache
import os
from pathlib import Path
import subprocess
import sys

import key_service as keys
import local_library
from prism_schema import CliDiag
from prism_stream import encode


@lru_cache(maxsize=1)
def engine():
    return local_library.load("prism/vault", "vault", {"inspect": ("bytes", "u64", "bytes")})


class Vault:
    def __init__(self, directory):
        self.fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        info = os.fstat(self.fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            os.close(self.fd)
            raise PermissionError("expected a private keyring directory")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        os.close(self.fd)
        self.fd = -1

    def identities(self):
        """Run the provider's redacted inventory operation in a fresh process."""
        result = subprocess.run([sys.executable, "-I", Path(keys.__file__).resolve(), str(self.fd),
                                 "--identities"], stdin=subprocess.DEVNULL, pass_fds=(self.fd,),
                                capture_output=True, timeout=10)
        raw = result.stdout
        if result.returncode or len(raw) % 32 or len(raw) > keys.MAX_IDENTITIES*32:
            raise PermissionError("Key inventory unavailable")
        return tuple(raw[i:i+32] for i in range(0, len(raw), 32))

    def _request(self, action, key, payload):
        if not keys.valid_name(key) or len(payload) > keys.LIMIT+keys.HEADER.size+keys.SIGNATURE:
            raise ValueError()
        name = key.encode("ascii")
        request = keys.REQUEST.pack(keys.ACTIONS.index(action), len(name), len(payload))
        result = subprocess.run([sys.executable, "-I", Path(keys.__file__).resolve(), str(self.fd)],
                                input=request+name+bytes(payload), pass_fds=(self.fd,), capture_output=True,
                                timeout=60)
        if result.returncode:
            raise PermissionError()
        return result.stdout

    def run(self, action, key, payload=b"", offset=0):
        try:
            suite = 1 if action in ("sign", "check") else 2
            if action in ("check", "open"):
                identity = keys.identifier(self._request("public", key, b""))
                n = engine().call("inspect", payload, suite, identity)
                if n == 0:
                    raise ValueError()
            result = self._request(action, key, payload)
            if action in ("check", "open") and n != len(result)+1:
                raise ValueError()
            if action in ("sign", "seal"):
                identity = keys.identifier(self._request("public", key, b""))
                if engine().call("inspect", result, suite, identity) != len(payload)+1:
                    raise ValueError()
            if action in ("import", "create"):
                if len(result) != 32:
                    raise ValueError()
                return encode(dict(identity=result.hex(), provisioning=action))
            return result
        except (OSError, ValueError, subprocess.TimeoutExpired):
            raise CliDiag("E_VAULT", offset, "key operation denied or authentication failed") from None

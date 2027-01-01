"""The Nocturne point-to-point broker protocol, encoded and checked by Vesper."""
from dataclasses import dataclass
from functools import lru_cache
import struct

import local_library

HEADER = 64
CHUNK = 1024
PAGE = 4096
INSPECT, FETCH, NEXT = 1, 2, 3
OK, DENIED, LIMIT, UNAVAILABLE = 1, 2, 3, 4


@lru_cache(maxsize=1)
def codec():
    return local_library.load("drivers/broker", "datagram", {
        "encode": ("buffer", "bytes", "u64", "u64"),
        "decode": ("bytes", "u64", "u64")
    }, ("drivers", "drivers/transport", "nucleus"))


@dataclass(frozen=True)
class Message:
    serial: int
    kind: int
    status: int = 0
    body: bytes = b""
    offset: int = 0
    total: int = 0

    def packet(self):
        for value, end in ((self.serial, 1 << 32), (self.kind, 256), (self.status, 256),
                           (self.offset, 65536), (self.total, 65536)):
            if type(value) is not int or not 0 <= value < end:
                raise ValueError("broker field out of range")
        if type(self.body) is not bytes or len(self.body) > CHUNK:
            raise ValueError("broker body too long")
        info = self.kind | self.status << 8 | len(self.body) << 16 | self.offset << 32 | self.total << 48
        raw = bytearray(HEADER+len(self.body))
        if codec().call("encode", raw, self.body, self.serial, info) != len(raw):
            raise ValueError("invalid broker message")
        return bytes(raw)

    @classmethod
    def read(cls, raw, *, reply=False, expected=None):
        if type(raw) is not bytes or not HEADER <= len(raw) <= HEADER+CHUNK:
            raise ValueError("wrong frame size")
        serial, = struct.unpack_from(">I", raw, 46)
        if expected is not None and serial != expected:
            raise ValueError("stale broker message")
        info = codec().call("decode", raw, serial, int(reply))
        if not info or ((info >> 16) & 65535) != len(raw)-HEADER:
            raise ValueError("invalid broker frame")
        return cls(serial, info & 255, (info >> 8) & 255, raw[HEADER:], (info >> 32) & 65535, info >> 48)

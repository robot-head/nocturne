"""Typed Chorus handshakes. Only a matching receipt releases the caller."""
from enum import IntEnum
from functools import lru_cache

import local_library


class Protocol(IntEnum):
    DISPLAY = 2
    ORIGIN = 3
    POD = 4
    HISTORY = 5
    RTKIT = 6
    GSP = 7
    AGX = 8
    DCP = 9


@lru_cache(maxsize=1)
def engine():
    return local_library.load("services/rendezvous", "rendezvous", {
        "explore": ("u64",), "complete": ("u64",)*5,
    }, ("build/vesper/packages/vesper-chorus",))


@lru_cache(maxsize=len(Protocol))
def project(profile):
    if not isinstance(profile, Protocol) or not engine().call("explore", int(profile)):
        raise ValueError("incomplete Chorus projection")
    return int(profile)


def complete(profile, channel, request, expected, reply):
    values = (channel, request, expected, reply)
    if any(type(n) is not int or not 0 < n < 1 << 64 for n in values):
        raise ValueError("invalid Chorus message")
    if engine().call("complete", project(profile), *values) != reply:
        raise ValueError("mismatched or incomplete Chorus transaction")
    return reply

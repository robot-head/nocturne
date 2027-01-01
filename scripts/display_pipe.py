"""Process-isolated .vsys envelope for Wasm display replies only."""
from functools import lru_cache
import struct
import subprocess

import local_program

FRAME = 1
DISPLAY = 2
DELIVERY = struct.Struct("<4sIQ")


@lru_cache(maxsize=1)
def broker():
    return local_program.build("lumen/envelope")


def read(lane, payload):
    if type(lane) is not int or lane not in (FRAME, DISPLAY) or type(payload) is not bytes:
        raise ValueError("unexpected display message")
    limit = 4194320 if lane == FRAME else 229400
    if not 20 <= len(payload) <= limit:
        raise ValueError("display message size")
    packet = DELIVERY.pack(b"NDP1", lane, len(payload))+payload
    p = subprocess.run([broker()], input=packet, env={}, close_fds=True,
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
    if p.returncode or len(p.stdout) != 8:
        raise ValueError("display rejected")
    height, width = struct.unpack("<II", p.stdout)
    if not width or not height:
        raise ValueError("empty display")
    return width, height

"""Serial controller of a reusable native Pulse scan worker."""
import atexit
from functools import lru_cache
import os
import select
from struct import Struct
import subprocess
import threading
import time

import local_program

HEADER = Struct("<QQQ")
WORD = Struct("<Q")
LIMIT = 16384
_lock = threading.Lock()
_process = None


@lru_cache(maxsize=1)
def worker():
    return local_program.build("vesperglass/tiler")


def _stop():
    global _process
    process, _process = _process, None
    if process:
        process.stdin.close()
        process.stdout.close()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


@atexit.register
def close():
    with _lock:
        _stop()


def _send(stream, data, deadline):
    part = memoryview(data)
    while part:
        if not select.select([], [stream], [], max(0, deadline-time.monotonic()))[1]:
            raise TimeoutError("blocked tile input")
        sent = os.write(stream.fileno(), part[:4096])
        if sent <= 0:
            raise BrokenPipeError("tile input closed")
        part = part[sent:]


def _get(stream, length, deadline):
    data = bytearray()
    while len(data) < length:
        if not select.select([stream], [], [], max(0, deadline-time.monotonic()))[0]:
            raise TimeoutError("blocked tile output")
        part = os.read(stream.fileno(), length-len(data))
        if not part:
            raise BrokenPipeError("tile worker stopped")
        data.extend(part)
    return data


def scan(rows, n, width, height):
    global _process
    if (not all(type(i) is int and 1 <= i <= LIMIT for i in (n, width, height))
            or len(rows) != n*56):
        raise ValueError("invalid geometry")
    with _lock:
        if not _process or _process.poll() is not None:
            _stop()
            _process = subprocess.Popen([worker()], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, bufsize=0)
        deadline = time.monotonic()+15
        try:
            _send(_process.stdin, HEADER.pack(n, width, height), deadline)
            _send(_process.stdin, rows, deadline)
            count, = WORD.unpack(_get(_process.stdout, WORD.size, deadline))
            if count > n+1:
                raise ValueError("invalid scan count")
            return (count, _get(_process.stdout, ((n+15)//16)*8, deadline) if count else b"")
        except BaseException:
            _stop()
            raise

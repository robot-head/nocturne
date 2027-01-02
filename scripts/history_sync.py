"""One bounded, bidirectional exchange of append-only Vesh history replicas."""
import argparse
from functools import lru_cache
import os
from pathlib import Path
import secrets
import selectors
import struct
import subprocess
import sys
import time

from blake3 import blake3

import local_library
import rendezvous
from rv64 import ROOT
from vesh_history import DOMAIN, locked, publish, read_existing, validate
from workspace import CAPACITY, Workspace

HEADER = struct.Struct("<4sHHQI")
OFFER, MERGED = 1, 2
ZERO = bytes(32)
LIMIT = HEADER.size + CAPACITY + len(ZERO)
PROFILE = rendezvous.Protocol.HISTORY


@lru_cache(maxsize=1)
def wire():
    return local_library.load("services/vesh/history", "historywire",
                              {"accept": ("bytes", "u64", "u64")})


def word(digest):
    """Chorus carries compact message IDs. The byte lane checks the full digest."""
    return int.from_bytes(digest[:8], "little") or 1


def checksum(parent, body):
    state = blake3(parent)
    state.update(body)
    return state.digest()


def encode(document, channel, *, parent=None):
    data = document.encode()
    kind = OFFER if parent is None else MERGED
    body = HEADER.pack(b"NVH1", kind, 0, channel, len(data))+data
    frame = body+checksum(ZERO if parent is None else parent, body)
    if not wire().call("accept", frame, kind, 0 if parent is None else channel):
        raise ValueError("inadmissible history exchange")
    return frame


def decode(frame, *, expected=0, parent=None):
    if type(frame) is not bytes or len(frame) > LIMIT:
        raise ValueError("invalid history envelope")
    kind = OFFER if parent is None else MERGED
    channel = wire().call("accept", frame, kind, expected)
    if not channel or checksum(ZERO if parent is None else parent, memoryview(frame)[:-32]) != frame[-32:]:
        raise ValueError("invalid history exchange")
    replica = Workspace.decode(frame[HEADER.size:-32], domain=DOMAIN, validate=validate)
    return channel, replica


def offer(path):
    with locked(path):
        document = read_existing(path)
        if document is None:
            raise FileNotFoundError("local history required")
    return encode(document, secrets.randbits(64) or 1)


def receive(path, request):
    """Commit before returning the acknowledgement. Lost replies are retryable."""
    channel, incoming = decode(request)
    parent = request[-32:]
    with locked(path):
        pending = read_existing(path)
        if pending is None:
            pending = incoming
        else:
            pending.merge(incoming)
        reply = encode(pending, channel, parent=parent)
        rendezvous.complete(PROFILE, channel, word(parent), word(parent), word(reply[-32:]))
        publish(path, pending)
    return reply


def finish(path, request, reply):
    channel, sent = decode(request)
    parent = request[-32:]
    _, result = decode(reply, expected=channel, parent=parent)
    # The peer must include the entire offer, even when its local log was
    # initially empty. Conflicting event contents fail during this merge.
    count = result.event_count
    result.merge(sent)
    if result.event_count != count:
        raise ValueError("history acknowledgement omitted an event")
    rendezvous.complete(PROFILE, channel, word(parent), word(parent), word(reply[-32:]))
    with locked(path):
        current = read_existing(path)
        if current is None:
            raise FileNotFoundError("local history was removed")
        # A shell may have appended while the network was in flight.
        current.merge(result)
        publish(path, current)
    return len(current)


def exchange(command, request, *, timeout=180):
    """Send one frame, close input, then read to EOF under one size and time budget."""
    deadline = time.monotonic()+timeout

    def remaining():
        left = deadline-time.monotonic()
        if left <= 0:
            raise TimeoutError("history transport timed out")
        return left

    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          bufsize=0) as proc, selectors.DefaultSelector() as poll:
        try:
            os.set_blocking(proc.stdin.fileno(), False)
            poll.register(proc.stdin, selectors.EVENT_WRITE)
            view = memoryview(request)
            while view:
                if not poll.select(remaining()):
                    raise TimeoutError("history offer stalled")
                size = proc.stdin.write(view)
                if not size:
                    raise BrokenPipeError("history offer refused")
                view = view[size:]
            poll.unregister(proc.stdin)
            proc.stdin.close()
            poll.register(proc.stdout, selectors.EVENT_READ)
            answer = bytearray()
            while True:
                if not poll.select(remaining()):
                    raise TimeoutError("history reply stalled")
                chunk = proc.stdout.read(min(65536, LIMIT+1-len(answer)))
                if not chunk:
                    break
                answer += chunk
                if len(answer) > LIMIT:
                    raise ValueError("oversized history reply")
            if proc.wait(timeout=remaining()):
                raise ValueError("history peer failed")
            return bytes(answer)
        except subprocess.TimeoutExpired as err:
            raise TimeoutError("history peer did not exit") from err
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def command(argv):
    from terminal import Invocation
    parser = Invocation(prog="vesh --sync-history", allow_abbrev=False,
                        description="Exchange redacted command shapes with a private Vesh history replica.")
    parser.add_argument("local", type=Path, help="private history file")
    parser.add_argument("peer", type=Path, nargs="?", help="private peer file, seeded if absent")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--receive", action="store_true", help="respond once on a trusted binary stream")
    mode.add_argument("--via", nargs=argparse.REMAINDER, help="transport argv ending in a Vesh responder")
    args = parser.parse_args(argv)
    if sum([args.peer is not None, args.receive, args.via is not None]) != 1 or args.via == []:
        parser.error("select a peer file, --receive or --via PROGRAM [ARG ...]")
    if args.receive and (sys.stdin.isatty() or sys.stdout.isatty()):
        parser.error("a responder requires a binary channel")
    if subprocess.run(["sh", ROOT/"scripts/vesper-source.sh"], cwd=ROOT,
                      stdout=subprocess.DEVNULL).returncode:
        raise ValueError("unavailable Chorus sources")
    rendezvous.project(PROFILE)
    if args.receive:
        request = sys.stdin.buffer.read(LIMIT+1)
        sys.stdout.buffer.write(receive(args.local, request))
    else:
        request = offer(args.local)
        launch = args.via or [sys.executable, ROOT/"bin/vesh", "--sync-history",
                              args.peer.absolute(), "--receive"]
        count = finish(args.local, request, exchange(launch, request))
        print(f"History synchronized   {count} local {'entry' if count == 1 else 'entries'}")
    return 0

"""Capture QEMU's scanout through a private, inherited QMP channel."""
import json
import os
from pathlib import Path
import selectors
import socket
import subprocess
from tempfile import TemporaryDirectory
import time

from rv64 import require


def _query(control, action, **arguments):
    request = json.dumps({"execute": action, "arguments": arguments})
    control.write(request.encode()+b"\n")
    for _ in range(64):
        line = control.readline(65536)
        require(line.endswith(b"\n"), "incomplete QEMU response")
        message = json.loads(line)
        if "return" in message:
            return message["return"]
        require("event" in message, f"QEMU {action} failed: {message}")
    raise ValueError("too many QEMU events")


def _until(process, marker):
    data = bytearray()
    deadline = time.monotonic()+90
    with selectors.DefaultSelector() as poll:
        poll.register(process.stdout, selectors.EVENT_READ)
        while not data.endswith(marker):
            require(poll.select(max(0, deadline-time.monotonic())), f"display boot timed out {data[-100:]!r}")
            part = os.read(process.stdout.fileno(), 65536)
            require(part and len(data)+len(part) <= 1 << 20, f"display session stalled {data[-100:]!r}")
            data.extend(part)
    return bytes(data)


def capture(arch, command, steps, final, *, fds=(), last_only=False):
    """Synchronize with each guest marker and capture the requested frames."""
    device, host = socket.socketpair()
    with device, host, TemporaryDirectory() as temp:
        args = [*command, "-chardev", f"socket,id=control,fd={device.fileno()}",
                "-mon", "chardev=control,mode=control"]
        host.settimeout(90)
        with subprocess.Popen(args, pass_fds=(device.fileno(), *fds), stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE) as process, host.makefile("rwb", buffering=0) as channel:
            device.close()
            try:
                hello = channel.readline(65536)
                require(hello and "QMP" in json.loads(hello), "no QEMU control channel")
                _query(channel, "qmp_capabilities")
                frames = []
                trace = bytearray()
                for index, (line, marker) in enumerate(steps):
                    if line:
                        process.stdin.write(line)
                        process.stdin.flush()
                    trace.extend(_until(process, marker))
                    if last_only and index+1 < len(steps):
                        continue
                    path = Path(temp)/f"frame-{index}.ppm"
                    _query(channel, "screendump", filename=str(path))
                    require(path.stat().st_size == 16+1024*512*3, "wrong display dimensions")
                    raw = path.read_bytes()
                    require(raw.startswith(b"P6\n1024 512\n255\n"), "unexpected framebuffer representation")
                    frames.append(raw[16:])
                data, _ = process.communicate(input=final, timeout=90)
                trace.extend(data)
                require(process.returncode == (33 if arch == "x86_64" else 0),
                        f"unexpected display exit {process.returncode}")
                return bytes(trace), frames
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()

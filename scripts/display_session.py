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


def _chord(control, *keys):
    events = [{"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": key}}}
              for down in (True, False) for key in (keys if down else reversed(keys))]
    _query(control, "input-send-event", events=events)


class Keys:
    """An edited command typed on the emulated keyboard, one echo at a time."""

    def __init__(self, line, *, completions=()):
        self.line = line
        self.completions = completions

    def send(self, process, control):
        require(self.line.endswith((b"\n", b"\x03")), "keyboard line needs a terminator")
        typed = bytearray()
        codes = {" ": ("spc",), "\b": ("backspace",), "-": ("minus",),
                 "\t": ("tab",), "=": ("equal",), "@": ("shift", "2"),
                 '"': ("shift", "apostrophe"), "|": ("shift", "backslash"), ">": ("shift", "dot")}
        require(self.line.count(b"\t") == len(self.completions), "missing keyboard completion")
        completions = iter(self.completions)
        for char in self.line[:-1].decode("ascii"):
            if char in codes:
                _chord(control, *codes[char])
            elif char.isupper():
                _chord(control, "shift", char.lower())
            else:
                require(char.isalnum(), "missing QEMU key code")
                _chord(control, char)
            echo = b"\b \b" if char == "\b" else char.encode("ascii")
            if char == "\t":
                echo = next(completions)
            require(_until(process, echo) == echo, "unexpected keyboard echo")
            typed.extend(echo)
        if self.line.endswith(b"\x03"):
            _chord(control, "ctrl", "c")
        else:
            _chord(control, "ret")
        return typed


class Chord(Keys):
    """A keyboard shortcut whose response is consumed by the next marker."""

    def __init__(self, *keys):
        self.keys = keys

    def send(self, process, control):
        _chord(control, *self.keys)
        return b""


def _pixels(channel, path):
    _query(channel, "screendump", filename=str(path))
    require(path.stat().st_size == 16+1024*512*3, "wrong display dimensions")
    raw = path.read_bytes()
    require(raw.startswith(b"P6\n1024 512\n255\n"), "unexpected framebuffer representation")
    return raw[16:]


def _attention(channel, path, original):
    """Wait for scanout changes independently of serial output."""
    def wait(opening):
        _chord(channel, "f12")
        end = time.monotonic()+12
        while time.monotonic() < end:
            frame = _pixels(channel, path)
            if (frame[:3] == b"\x40\xd7\xdc") == opening:
                return frame
            time.sleep(0.02)
        raise ValueError(f"F12 did not {'open' if opening else 'close'} inspection")

    inspection = wait(True)
    # None of these keys should echo, become part of a command, or exit.
    _chord(channel, "x")
    _chord(channel, "ret")
    _chord(channel, "ctrl", "d")
    require(wait(False) == original, "attention changed the underlying terminal")
    return inspection


def capture(arch, command, steps, final, *, fds=(), last_only=False, inspect=None):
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
                    if isinstance(line, Keys):
                        trace.extend(line.send(process, channel))
                    elif line:
                        process.stdin.write(line)
                        process.stdin.flush()
                    trace.extend(_until(process, marker))
                    if last_only and index+1 < len(steps):
                        continue
                    path = Path(temp)/f"frame-{index}.ppm"
                    frames.append(_pixels(channel, path))
                    if inspect is not None and index in inspect:
                        inspect[index] = _attention(channel, path, frames[-1])
                if final is None:
                    _chord(channel, "ctrl", "d")
                data, _ = process.communicate(input=final, timeout=90)
                trace.extend(data)
                require(process.returncode == (33 if arch == "x86_64" else 0),
                        f"unexpected display exit {process.returncode}")
                return bytes(trace), frames
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()

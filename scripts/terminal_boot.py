"""Link the guest terminal and capture its live screen after serial commands."""
import json
import os
import struct
import sys
import zlib

from boot_abi import check_manifests
from capsule import ABI, TARGETS, capsule
import display_session
from native import compile_object
import ramfb
from rv64 import ROOT, SPLASH, require


TERMINAL = ROOT/"vesperglass/terminal"
ART = TERMINAL/"data/atlas.bin"
EXPORTS = {name: ["word_buffer", "bytes", "u64", "u64"] for name in ("feed", "start")}


def user(work, arch, loader, module, adapter, *, quiet=False):
    target = TARGETS[arch][1]+"-unknown-linux-gnu"
    renderer = compile_object(TERMINAL, work, "monitor", EXPORTS, target, quiet=quiet)
    check_manifests(work, arch, ("monitor",))
    flags = ["-DNOCTURNE_DISPLAY", "-DNOCTURNE_ATLAS="+json.dumps(str(ART)),
             "-DNOCTURNE_SPLASH="+json.dumps(str(SPLASH))]
    return capsule(work, arch, module, loader, [ABI/"runtime.c", adapter, TERMINAL/"monitor.c",
                                               TERMINAL/"atlas.S"], name="user",
                   defines=flags, extra_objects=[renderer])


def arguments(command, *, show):
    """Leave -kernel and its operand last for the portable volume launcher."""
    require(command[-2] == "-kernel", "unexpected QEMU kernel position")
    args = ramfb.attach(command[:-2])
    if show:
        index = args.index("-display")
        require(args[index+1] == "none", "unexpected QEMU display")
        del args[index:index+2]
    return [*args, *command[-2:]]


def png(frame):
    def chunk(kind, data):
        return struct.pack(">I", len(data))+kind+data+struct.pack(">I", zlib.crc32(kind+data))
    require(len(frame) == 1024*512*3, "bad display extent")
    scanlines = b"".join(b"\0"+frame[i:i+3072] for i in range(0, len(frame), 3072))
    header = struct.pack(">2I5B", 1024, 512, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR", header)
            +chunk(b"IDAT", zlib.compress(scanlines, 9))+chunk(b"IEND", b""))


def scripted(arch, args, fds, commands, path, prompt, retired):
    """Capture the prompt at the end of the script. QMP never reads guest data as a command."""
    if commands is None:
        commands = b"" if sys.stdin.isatty() else sys.stdin.buffer.read(65537)
    require(len(commands) <= 65536, "display input exceeds 64 KiB")
    lines = commands.replace(b"\r\n", b"\n").replace(b"\r", b"\n").splitlines()
    if lines and lines[-1].strip() == b"exit":
        lines.pop()
    require(all(line.strip() != b"exit" and b"\x04" not in line for line in lines),
            "only a final exit is supported for captures")
    marker = b"\n"+prompt
    steps = [(b"", marker), *((line+b"\n", marker) for line in lines)]
    require(path.suffix.lower() == ".png", "use a .png capture path")
    # Refuse to overwrite an existing capture before sending any guest writes.
    with path.open("xb") as out:
        try:
            trace, (frame,) = display_session.capture(arch, args, steps, b"exit\n",
                                                     fds=fds, last_only=True)
            require(trace.startswith(SPLASH.read_bytes()) and trace.endswith(retired),
                    "incomplete display session")
            out.write(png(frame))
            out.flush()
        except BaseException:
            # Only undo our own empty/partial output.
            if os.path.samestat(os.fstat(out.fileno()), path.lstat()):
                path.unlink()
            raise
    return trace


def _render(arch, access, text):
    """Replay the serial bytes with the host target of the same Vesper package."""
    import local_library
    engine = local_library.load("vesperglass/terminal", "monitor", EXPORTS)
    pixels = bytearray(2 << 20)
    art = ART.read_bytes()
    state = engine.call("start", pixels, art, TARGETS[arch][0], access)
    require(state == 1, "bad terminal layout")
    for value in text:
        state = engine.call("feed", pixels, art, state, value)
        require(state != 0, "terminal refused its own byte stream")
    rgb = bytearray(1024*512*3)
    rgb[0::3], rgb[1::3], rgb[2::3] = pixels[2::4], pixels[1::4], pixels[0::4]
    return bytes(rgb)


def check(arch, command, prompt, retired, *, devices=(), fds=(), access=0):
    grant = (b"", b" | oxbow:r", b" | oxbow:rw")[access]
    wallet = b"[console:rw | frame:rw | display:rw"+grant+b"]"
    args = [*arguments(command, show=False), *devices]
    steps = [(b"", prompt), (b"frame put \"evening stax\br\"\n", prompt),
             (b"prism vscan e\n", prompt), (b"prism sysinfo\n", prompt)]
    trace, frames = display_session.capture(arch, args, steps, b"exit\n", fds=fds)
    splash = SPLASH.read_bytes()
    require(trace.startswith(splash) and trace.endswith(retired), "incomplete graphical session")
    rows = trace.split(prompt)
    require(len(rows) == 5 and wallet in rows[0] and wallet in rows[3]
            and b"12 bytes written\n" in rows[1] and b"matches=2 0 2\n" in rows[2]
            and b"Selector: 129\n" in rows[3], "display wallet, shell or search mismatch")
    # Only the boot banner and user task output are drawn. Supervisor
    # diagnostics between them stay on the physical serial port.
    text = splash+b"".join(rows[0].splitlines(keepends=True)[-5:])+prompt
    for index, captured in enumerate(frames):
        if index:
            text += rows[index]+prompt
        require(captured == _render(arch, access, text), f"{arch} terminal pixels differ at step {index}")
    print(f"{arch} guest and host terminal match on {len(frames)} full frames")
    return trace

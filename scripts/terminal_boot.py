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
EXPORTS["present"] = ["word_buffer", "bytes", "u64", "bytes"]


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


def renderer():
    import local_library
    return local_library.load("vesperglass/terminal", "monitor", EXPORTS,
                              ("services/conduit", "vesperglass/raster", "folio/page", "folio/metrics", "lumen/view"))


def inspector():
    import local_library
    return local_library.load("nucleus/display", "screen", ramfb.EXPORTS, ("vesperglass/raster",))


def render(arch, access, text, packets=(), *, snapshot=None):
    """Replay bytes and independently generated data frames at known boundaries."""
    engine = renderer()
    pixels = bytearray(2 << 20)
    art = ART.read_bytes()
    state = engine.call("start", pixels, art, TARGETS[arch][0], access)
    require(state == 1, "bad terminal layout")
    start = 0
    for end, packet in [*packets, (len(text), None)]:
        require(start <= end <= len(text), "invalid panel boundary")
        for value in text[start:end]:
            state = engine.call("feed", pixels, art, state, value)
            require(state != 0, "terminal refused its own byte stream")
        if packet is not None:
            state = engine.call("present", pixels, art, state, packet)
            require(state != 0, "terminal refused a reference packet")
        start = end
    if snapshot is not None:
        client = bytes(pixels)
        pixels = bytearray(len(client))
        require(inspector().call("inspect", pixels, client, art, TARGETS[arch][0], access, snapshot) == 1,
                "inspection refused its own board snapshot")
    rgb = bytearray(1024*512*3)
    rgb[0::3], rgb[1::3], rgb[2::3] = pixels[2::4], pixels[1::4], pixels[0::4]
    return bytes(rgb)


def check_folio(arch, args, prompt, retired):
    from display_session import Keys, Chord
    from test_ramfb_terminal import folio_packet, FOLIO_CLOSE

    original = b"fn main() -> u64 {\n    let total = 21;\n    total\n}"
    put = b'frame put "'+original.replace(b"\n", b"\\n")+b'"\n'
    steps = [(b"", prompt), (put, prompt), (Keys(b"folio\n"), b"}<|>\n"),
             (Chord("up"), b" <|>   total\n"), (Chord("end"), b"    total<|>\n"),
             (b" * 2", b" * 2"), (Chord("ctrl", "z"), b"    total * <|>\n"),
             (Chord("ctrl", "y"), b"    total * 2<|>\n"), (Chord("ctrl", "o"), prompt),
             (b"frame show\n", prompt)]
    shots = {5: None}
    trace, frames = display_session.capture(arch, args, steps, None, inspect=shots)
    rows = trace.split(prompt)
    end = original.index(b"\n}")
    updated = original[:end]+b" * 2"+original[end:]
    opening = b"folio\nFolio  Ctrl-O apply to frame   Ctrl-C discard   Ctrl-L view\n"
    applied = b"\nFolio  applied "+str(len(updated)).encode()+b" bytes\n"
    require(len(rows) == 5 and rows[2].startswith(opening) and rows[2].endswith(applied)
            and rows[3] == b"frame show\n"+updated.replace(b"\n", b"\\x0a")+b"\n"
            and rows[4] == b"\n"+retired, f"{arch} Folio keyboard transaction failed")
    # Independently encode each view. Serial echoes stay off the draft and
    # only the final applied result should remain on the terminal.
    text = SPLASH.read_bytes()+b"".join(rows[0].splitlines(keepends=True)[-5:])+prompt
    inputs = [b"", rows[1]+prompt, opening, b"", b"", b"", b"", b"", applied+prompt, rows[3]+prompt]
    views = {2: folio_packet(original, len(original)),
             3: folio_packet(original, original.index(b"    total")+1),
             4: folio_packet(original, end),
             5: folio_packet(updated, end+4, 4, 0, 4),
             6: folio_packet(original[:end]+b" * "+original[end:], end+3, 3, 1, 5),
             7: folio_packet(updated, end+4, 4, 0, 6),
             8: FOLIO_CLOSE}
    packets = []
    for i, (frame, echo) in enumerate(zip(frames, inputs, strict=True)):
        if i == 8:
            packets.append((len(text), views[i]))
        text += echo
        if 2 <= i <= 7:
            packets.append((len(text), views[i]))
        require(frame == render(arch, 0, text, packets), f"{arch} Folio pixels differ at step {i}")
        if i in shots:
            require(shots[i] == render(arch, 0, text, packets, snapshot=(129 << 4) | 12),
                    f"{arch} Folio inspection snapshot differs")
    print(f"{arch} Folio matched {len(frames)} full frames and F12 during editing")


def check_reader(arch, args, prompt, retired):
    from display_session import Keys
    from test_ramfb_terminal import reader_packet

    document = b"<h1>First</h1>"+b"one<br>"*15+b"<p>Last</p>"
    steps = [(b"", prompt), (b'frame put "'+document+b'"\n', prompt),
             (Keys(b"lu\t\n", completions=(b"men",)), prompt), (b"lumen 2\n", prompt)]
    snapshots = {2: None}
    trace, frames = display_session.capture(arch, args, steps, None, inspect=snapshots)
    require(b"lumen\nLumen  frame  page=1/2\n| # First\n"+b"| one\n"*15+prompt in trace
            and b"lumen 2\nLumen  frame  page=2/2\n| Last\n"+prompt in trace
            and trace.endswith(retired), f"{arch} Lumen pagination mismatch")
    # Each completed reading page replaces the entire client text area.
    for page, rows in enumerate((b"\3First\n"+b"\1one\n"*15, b"\1Last\n"), 1):
        packet = reader_packet(rows, len(document), page=page, pages=2)
        require(frames[page+1] == render(arch, 0, prompt, [(0, packet)]),
                f"{arch} Lumen pixels differ on page {page}")
        if page+1 in snapshots:
            reference = render(arch, 0, prompt, [(0, packet)], snapshot=(129 << 4) | 12)
            require(snapshots[page+1] == reference, f"{arch} Lumen F12 mismatch")
    print(f"{arch} Lumen paging, Tab and F12 passed")


def check(arch, command, prompt, retired, *, devices=(), fds=(), access=0, keyboard=False):
    from guest_keyboard import device
    from test_ramfb_terminal import grid_packet, plot_packet

    grant = (b"", b" | oxbow:r", b" | oxbow:rw")[access]
    wallet = b"[console:rw | frame:rw | display:rw"+grant+b"]"
    args = [*arguments(command, show=False), *devices]
    steps = [(b"", prompt), (b"frame put \"evening stax\br\"\n", prompt),
             (b"prism vscan e\n", prompt), (b"prism sysinfo\n", prompt),
             (b"prism vscan e |>> conduit --grid\n", prompt),
             (b"vscan e |>> conduit --plot\n", prompt),
             (b"frame put "+b"a"*32+b"\n", prompt),
             (b"vscan aa |>> conduit --grid\n", prompt),
             (b"vscan aa |>> conduit --plot\n", prompt),
             (b"vscan z |>> conduit --grid\n", prompt)]
    inspect = {}
    if keyboard:
        args.extend(device(arch, mmio_configured=bool(access)))
        # Both input sources stay live. Type more than a queue's worth
        # of keys, then exercise cancellation and retirement without UART.
        for i in (1, 4, 5):
            steps[i] = display_session.Keys(steps[i][0]), prompt
        inspect = {0: None, len(steps): None, len(steps)+1: None}
        steps += [(b"frame unmap\n", prompt), (b"frame map\n", prompt),
                  (display_session.Keys(b"vs\t aa |>> vr\t --su\t@o\t\n",
                                       completions=(b"can", b"el", b"m=", b"ffset")), prompt),
                  (display_session.Keys(b"frame scrub\x03"), prompt),
                  (display_session.Keys(b"echo Ok\n"), prompt)]
    trace, frames = display_session.capture(arch, args, steps, None if keyboard else b"exit\n",
                                            fds=fds, inspect=inspect)
    splash = SPLASH.read_bytes()
    require(trace.startswith(splash) and trace.endswith(retired), "incomplete graphical session")
    rows = trace.split(prompt)
    if keyboard:
        require(rows[10:12] == [b"frame unmap\n"+wallet.replace(b"frame:rw", b"frame:unmapped")+b"\n",
                                b"frame map\n"+wallet+b"\n"], "unexpected inspection transcript")
        require(rows[-4] == b'vscan aa |>> vrel --sum=@offset\n{"sum":465}\n',
                "keyboard MATCH completion or reduction failed")
        require(rows[-3:] == [b"frame scrub\ncancelled\n", b"echo Ok\nOk\n", b"\n"+retired],
                "keyboard command, cancellation or Ctrl-D failed")
    require(len(rows) == len(steps)+1 and len(frames) == len(steps)
            and wallet in rows[0] and wallet in rows[3]
            and b"12 bytes written\n" in rows[1] and b"matches=2 0 2\n" in rows[2]
            and b"Selector: 129\n" in rows[3]
            and rows[4].endswith(b"matches=2  grid rows=2\n")
            and rows[5].endswith(b"matches=2  plot bytes/bin=1\n")
            and rows[6].endswith(b"32 bytes written\n")
            and rows[7].endswith(b"matches=31  grid rows=16\n")
            and rows[8].endswith(b"matches=31  plot bytes/bin=1\n")
            and rows[9].endswith(b"matches=0\n"), "display wallet, shell or search mismatch")
    # Only the boot banner and user task output are drawn. Supervisor
    # diagnostics between them stay on the physical serial port.
    text = splash+b"".join(rows[0].splitlines(keepends=True)[-5:])+prompt
    packets = []
    reference = {4: grid_packet([(0, 1, 1), (2, 1, 1)]),
                 5: plot_packet([1, 0, 1]+[0]*9),
                 7: grid_packet([(i, 2, 1) for i in range(16)]),
                 8: plot_packet([1]*31+[0])}
    for index, captured in enumerate(frames):
        if index:
            text += rows[index]
            if index in reference:
                packets.append((len(text), reference[index]))
            text += prompt
        require(captured == render(arch, access, text, packets),
                f"{arch} terminal pixels differ at step {index}")
        if index in inspect:
            snapshot = (129 << 4) | (4 if index == 10 else 12)
            require(inspect[index] == render(arch, access, text, packets, snapshot=snapshot),
                    f"{arch} F12 inspection differs at step {index}")
    print(f"{arch} guest and host terminal match on {len(frames)} full frames"
          + (f" and {len(inspect)} F12 snapshots with VirtIO keyboard" if keyboard else ""))
    if keyboard and not access and not devices and not fds:
        check_folio(arch, args, prompt, retired)
        check_reader(arch, args, prompt, retired)
    return trace

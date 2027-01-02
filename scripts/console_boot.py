"""Boot an unprivileged Vesh session on Nocturne with an optional display."""
import argparse
from contextlib import ExitStack, nullcontext
from hashlib import sha256
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from boot_abi import verify as verify_abi
from capsule import ABI, TARGETS, capsule, pair
from console_bundle import pack
from guest_disk import attach
from guest_keyboard import device as keyboard_device
from native import Library, compile_object
import machine_image
import paired
import ports
import rv64
import volume_boot
import terminal_boot
from rv64 import ROOT, SPLASH, require

USER = ROOT/"services/vesh/console"
WORKER = ROOT/"services/vesh/worker"
LABEL = {
    "riscv64": "RV64  Sv48  U-mode",
    "aarch64": "AArch64  EL0",
    "x86_64": "x86_64  PML4  CPL3",
}
PROMPT = b"vesh> "
RETIRED = b"Nucleus  donation retired\n"


def command(arch, image, harts):
    args = ["-m", "128M", "-smp", str(harts), "-display", "none", "-monitor", "none",
            "-nic", "none", "-chardev", "stdio,id=terminal,signal=off",
            "-serial", "chardev:terminal", "-kernel", image]
    if arch == "riscv64":
        return [rv64.QEMU, "-machine", "virt", "-cpu", "rv64", "-bios", "none", *args]
    if arch == "aarch64":
        return [os.getenv("QEMU_AARCH64", "qemu-system-aarch64"), "-machine",
                "virt,gic-version=3", "-cpu", "max", *args]
    return [os.getenv("QEMU_X86_64", "qemu-system-x86_64"), "-machine", "pc", "-cpu", "max",
            "-no-reboot", "-device", "isa-debug-exit,iobase=0xf4,iosize=0x04", *args]


def boot(arch, image, harts, commands=None, *, volume=None, writable=False,
         display=False, capture=None, show=False, broker=None, keyboard=False):
    # Use a pipe for a scripted run. An interactive run hands the TTY to
    # QEMU directly, with signal processing disabled on the serial input.
    if commands is None and not sys.stdin.isatty():
        commands = sys.stdin.buffer.read(65537)
    if commands is not None:
        require(len(commands) <= 65536, "serial input exceeds 64 KiB")
        if commands and not commands.endswith((b"\r", b"\n")):
            commands += b"\n"
    require(not writable or volume is not None, "a writable grant requires a volume")
    require(not keyboard or display or capture, "keyboard requires a display")
    disk = attach(volume, writable=writable, arch=arch) if volume is not None else nullcontext(([], ()))
    with ExitStack() as resources:
        devices, fds = resources.enter_context(disk)
        args = command(arch, image, harts)
        if display or capture:
            args = terminal_boot.arguments(args, show=show and not capture)
        args.extend(devices)
        if broker is not None:
            from guest_network import connect
            extra, inherited = resources.enter_context(connect(broker, arch, mmio_configured=volume is not None))
            index = args.index("-nic")
            require(args[index+1] == "none", "unexpected network configuration")
            args[index:index+2] = extra
            fds = (*fds, *inherited)
        if keyboard:
            args.extend(keyboard_device(arch, mmio_configured=broker is not None or volume is not None))
        if capture:
            return terminal_boot.scripted(arch, args, fds, commands, capture, PROMPT, RETIRED)
        if commands is not None:
            result = subprocess.run(args, input=commands+b"exit\n", pass_fds=fds,
                                    stdout=subprocess.PIPE, timeout=600 if volume is not None or display or broker else 90)
        else:
            result = subprocess.run(args, pass_fds=fds)
    require(result.returncode == (33 if arch == "x86_64" else 0),
            f"{arch} supervisor exit {result.returncode}, tail {(result.stdout or b'')[-128:]!r}")
    if result.stdout is not None:
        require(result.stdout.startswith(SPLASH.read_bytes()) and result.stdout.endswith(RETIRED),
                f"{arch} incomplete capsule retirement")
    return result.stdout


def check_marks():
    for name, width in (("login", 17), ("sysinfo", 39)):
        lines = (ROOT/f"brand/{name}.txt").read_text().splitlines()
        expected = "".join(s[:width].rstrip()+"\n" for s in lines).encode("ascii")
        require((USER/f"data/{name}.txt").read_bytes() == expected, f"stale {name} glyph")


def wire_rows():
    """Check the shared Prism wire kernels through the actual frame mapping."""
    yield b"frame put abcdefgh\n", b"8 bytes written\n"
    yield b"prism vwire\n", b"abcdefgh\n"
    yield b"prism vw\t --fo\the\t\n", b"6162636465666768\n"
    for width in (1, 2, 4, 8):
        for endian in ("big", "little"):
            offset = 8 - width
            value = int.from_bytes(b"abcdefgh"[offset:], endian)
            options = f"--offset={offset} --width={width}"
            if endian == "little":
                options += " --little"
            yield (f"prism vwire {options}\n".encode(),
                   f'{{"offset":{offset},"width":{width},"value":{value}}}\n'.encode())
    yield b"prism vpatch --offset=1 --width=2 --value=20044 --little\n", b"patched 2 bytes at 1\n"
    yield b"frame show\n", b"aLNdefgh\n"
    for args in (b"--offset=1 --value=0", b"--offset=0 --width=3 --value=0",
                 b"--offset=0 --width=1 --value=0 --value=3",
                 b"--offset=0 --width=8 --value=18446744073709551616"):
        yield b"prism vpatch "+args+b"\n", b"invalid wire options\n"
    for args in (b"--offset=7 --width=2 --value=4", b"--offset=0 --width=1 --value=256"):
        yield b"prism vpatch "+args+b"\n", b"E_WIRE_CORRUPT\n"
    yield b"prism vwire --format=raw\n", b"aLNdefgh\n"
    yield b"prism vpatch --offset=0 --width=8 --value=18446744073709551615\n", b"patched 8 bytes at 0\n"
    yield b"prism vwire --format=utf8\n", b"E_WIRE_CORRUPT\n"
    yield b"prism vwire --format=raw\n", b"\\xff"*8+b"\n"
    yield b"frame put 1b00Ff\n", b"6 bytes written\n"
    yield b"prism vwire --format=unhex |> frame put\n", b"3 bytes written\n"
    yield b"frame show\n", b"\\x1b\\x00\\xff\n"
    yield b"prism vwire --format=frame |> frame put\n", b"E_WIRE_CORRUPT\n"
    yield b"frame show\n", b"\\x1b\\x00\\xff\n"
    for bad in (b"ab1", b"ab0g"):
        yield b"frame put "+bad+b"\n", str(len(bad)).encode()+b" bytes written\n"
        yield b"prism vwire --format=unhex |> frame put\n", b"E_WIRE_CORRUPT\n"
        yield b"frame show\n", bad+b"\n"
    yield b"frame put evening\n", b"7 bytes written\n"
    yield b"prism vwire --format=frame |> frame put\n", b"31 bytes written\n"
    yield b"prism vwire --format=inspect\n", b'{"kind":4,"schema":944133205,"rows":0,"bytes":7}\n'
    yield b"prism vpatch --offset=22 --width=1 --value=1\n", b"patched 1 byte at 22\n"
    yield b"prism vwire --format=inspect\n", b"E_WIRE_CORRUPT\n"
    yield b"frame put 0123456789abcdef\n", b"16 bytes written\n"
    for power in range(5, 13):
        yield b"prism vwire --format=hex |> frame put\n", f"{1 << power} bytes written\n".encode()
    yield b"prism vwire --format=hex |> frame put\n", b"frame capacity exceeded\n"
    yield b"prism vpatch --offset=4095 --width=1 --value=123\n", b"patched 1 byte at 4095\n"
    yield b"prism vwire --offset=4095 --width=1\n", b'{"offset":4095,"width":1,"value":123}\n'
    yield b"prism vwire --offset=4096 --width=1\n", b"E_WIRE_CORRUPT\n"


def session_test(arch, image, harts, *, runner=boot):
    check_marks()
    note = b"day | night"
    worker = b"vscan  [endpoint:reply]\n"
    replies = 0

    def search(line, length, width, offsets, *, prefix=b"prism ", pipe=b"", total=None):
        nonlocal replies
        # STREAM, pattern and text DATA chunks, FINISH.
        replies += 2 + (length + width + 6)//7
        if total is not None:
            count = f'"count":{len(offsets)},' if b"--count" in pipe.split() else ""
            body = "{" + count + f'"sum":{total}' + "}\n"
        elif b"--count" in pipe.split():
            body = '{"count":'+str(len(offsets))+"}\n"
        else:
            body = f"matches={len(offsets)}" + "".join(f" {i}" for i in offsets) + "\n"
        return prefix+b"vscan "+line+pipe+b"\n", body.encode("ascii")

    # Keep commands in one stream to exercise UART backpressure, quoting,
    # CRLF, cancellation, rejected input and transitions between mappings.
    rows = [
        (b"prism ps-cap\r\n", b"init  selector=129 [console:rw | frame:rw]\n"+worker),
        (b'frame put "day | night"\n', b"11 bytes written\n"),
        (b"prism sysinfo\n", None),
        (b"vscan ay |>> conduit --grid\n", b"display unavailable\n"),
        (b"prism vscan ay |>> conduit --plot\n", b"display unavailable\n"),
        (b"vscan ay |> conduit --plot\n", b"unknown command or arguments\n"),
        (b"prism net-cap\n", b"network unavailable\n"),
        (b'prism fetch "https://nocturne.invalid/"\n', b"network unavailable\n"),
        search(b"ay", len(note), 2, [1]),
        search(b'"|"', len(note), 1, [4]),
        search(b"dawn", len(note), 4, []),
        (b"frame unmap\n", b"[console:rw | frame:unmapped]\n"),
        (b"frame show\n", b"frame unavailable\n"),
        (b"frame put empty\n", b"frame unavailable\n"),
        (b"oxbow info\n", b"volume unavailable\n"),
        (b"prism lsd\n", b"volume unavailable\n"),
        (b"prism vscan day\n", b"frame unavailable\n"),
        (b"prism vwire\n", b"frame unavailable\n"),
        (b"prism vpatch --offset=0 --width=1 --value=0\n", b"frame unavailable\n"),
        (b"prism ps-cap\n", b"init  selector=129 [console:rw | frame:unmapped]\n"+worker),
        (b"frame map\n", b"[console:rw | frame:rw]\n"),
        (b"frame show\n", note+b"\n"),
        (b"frame put $value\n", b"usage: frame put TEXT | show | scrub | unmap | map\n"),
        (b"'exit'\n", b"unknown command or arguments\n"),
        (b'frame put "unterminated\n', b"syntax error\n"),
        (b"exit"+b" "*157+b"\n", b"line rejected\n"),
        (b"exit\xff\n", b"line rejected\n"),
        (b"exit\x1b[2J\n", b"line rejected\n"),
        (b"exit\x03", b"cancelled\n"),
        (b"frame show\n", note+b"\n"),
        (b"echo moonx\x7f\n", b"moon\n"),
        (b"ec\t stars\n", b"stars\n"),
        (b"ec\tX\x7f moon\n", b"moon\n"),
        (b"prism fe\t\n", b"unavailable in serial profile\n"),
        (b"ec\xff\t\n", b"line rejected\n"),
        (b"exit"+b" "*153+b"ec\t\n", b"unknown command or arguments\n"),
        *wire_rows(),
        (b"frame put ababa\n", b"5 bytes written\n"),
        search(b"aba", 5, 3, [0, 2]),
        search(b"aba", 5, 3, [0, 2], prefix=b"", pipe=b" |>> vrel --count"),
        search(b"aba", 5, 3, [2, 0], pipe=b" |> vsort --reverse"),
        search(b"aba", 5, 3, [2], pipe=b" |>> vtop --tail --limit=1"),
        search(b"zzz", 5, 3, [], pipe=b" |> vtop --by=@line"),
        (b"vscan a |> vtop --limit=0\n", b"unknown command or arguments\n"),
        (b"vscan a |> vsort --by=path\n", b"unknown command or arguments\n"),
        (b"vscan a |> vtop --tail --tail\n", b"unknown command or arguments\n"),
        search(b"aba", 5, 3, [0, 2], total=2, pipe=b" |>> vr\t --su\t@o\t"),
        search(b"aba", 5, 3, [2], pipe=b" |> vrel --field=@offset --gt=0"),
        search(b"aba", 5, 3, [], pipe=b" |>> vrel --eq=2 --field=length --sum=@length", total=0),
        (b'frame put "aaa\\naaa"\n', b"7 bytes written\n"),
        search(b"aa", 7, 2, [4, 5, 0], prefix=b"", pipe=b" |>> vt\t --by=@li\t --li\t3"),
        search(b"aa", 7, 2, [0, 1, 4], pipe=b" |>> vtop --by=line --tail --limit=3"),
        search(b"aa", 7, 2, [4, 5, 0, 1], pipe=b" |> vsort --reverse --by=@line"),
        search(b"aa", 7, 2, [0, 1, 4, 5], pipe=b" |> vsort --by=length --reverse"),
        search(b"aa", 7, 2, [4, 5], prefix=b"", total=9,
               pipe=b" |>> vrel --field=@line --eq=2 --count --sum=offset"),
        search(b"aa", 7, 2, [1, 4, 5], total=5,
               pipe=b" |> vrel --field=@offset --ge=1 --sum=line --count"),
        search(b'"\\n"', 7, 1, [3], total=1, pipe=b" |> vrel --sum=line"),
        search(b"aa", 7, 2, [0, 1, 4, 5], total=8,
               pipe=b" |>> vrel --lt=18446744073709551615 --field=@offset --sum=length"),
        (b"vscan a |> vrel --sum=@severity\n", b"unknown command or arguments\n"),
        (b"vscan a |> vrel --count --count\n", b"unknown command or arguments\n"),
        (b"vscan a |> vrel --eq=1\n", b"unknown command or arguments\n"),
        (b"vscan a |> vrel --field=line --ge=18446744073709551616\n", b"unknown command or arguments\n"),
        (b"vscan a |~> vrel --count\n", b"unknown command or arguments\n"),
        (b'vscan a |> "vrel" --count\n', b"unknown command or arguments\n"),
        (b"vscan a |> vrel $flag\n", b"unknown command or arguments\n"),
        (b"prism vscan a |> vrel --count extra\n", b"unknown command or arguments\n"),
        (b'frame put "a\\tb\\ta"\n', b"5 bytes written\n"),
        search(b'"\\t"', 5, 1, [1, 3]),
        (b'prism vscan ""\n', b"empty pattern\n"),
        (b"prism vscan $value\n", b"unknown command or arguments\n"),
        (b"frame put "+b"x"*150+b"\n", b"150 bytes written\n"),
        search(b"x", 150, 1, range(150)),
        search(b"x", 150, 1, range(149, -1, -1), pipe=b" |>> vsort --reverse"),
        search(b"x", 150, 1, range(10), pipe=b" |> vtop"),
        search(b"xx", 150, 2, range(139, 149), pipe=b" |>> vtop --tail"),
        search(b"xx", 150, 2, range(148, 62, -1), pipe=b" |> vtop --by=offset --limit=86"),
        search(b"x", 150, 1, range(150), pipe=b" |>> vtop --limit=65536 --by=@length"),
        search(b"xx", 150, 2, range(149), pipe=b" |> vrel --count"),
        search(b"xx", 150, 2, range(64, 149), total=sum(range(64, 149)),
               pipe=b" |>> vrel --sum=offset --field=@offset --ge=64 --count"),
        (b"frame scrub\n", b"4096 bytes cleared\n"),
        (b"frame show\n", b"\n"),
        search(b"x", 0, 1, []),
        (b"prism pulse-top\n", None),
        (b"frame unmap\n", b"[console:rw | frame:unmapped]\n"),
        (b"exit\n", RETIRED),
    ]
    output = runner(arch, image, harts, b"".join(c for c, _ in rows))
    require(b"vesh> prism fe\n" in output and b"vesh> echo stars\nstars\n" in output,
            f"{arch} completion ignored the active wallet")
    start, *answers = output.split(PROMPT)
    require(len(rows) == len(answers), f"{arch} unexpected transcript {output[-512:]!r}")
    glyph = (USER/"data/login.txt").read_bytes().splitlines()
    require(all(line.startswith(prefix) for line, prefix in
                zip(start.splitlines()[-5:], glyph, strict=True)), "missing login mark")
    require(b"vesh @ virt  wallet [console:rw | frame:rw]" in start, "incorrect login wallet")
    for (line, expected), answer in zip(rows, answers, strict=True):
        command_echo, sep, body = answer.partition(b"\n")
        require(sep and b"\x1b" not in answer and b"\xff" not in answer, "unsafe serial echo")
        if line.isascii() and all(32 <= b < 127 for b in line.rstrip(b"\r\n")):
            require(command_echo == line.rstrip(b"\r\n")[:160], "incorrect echo")
        if expected is not None:
            require(body == expected, f"{arch} {line!r} returned {body!r}")
        elif line.startswith(b"prism sysinfo"):
            symbol = (USER/"data/sysinfo.txt").read_bytes().splitlines()
            fields = body.splitlines()
            require(len(fields) == len(symbol) == 13 and
                    all(row.startswith(stroke.ljust(39)) for row, stroke in zip(fields, symbol)),
                    "incorrect sysinfo mark")
            page = b"16" if b"Translation  TG0=16KiB " in start else b"4"
            isa = b"x86_64  PML5  CPL3" if b"x86-64  IDT  PML5\n" in start else LABEL[arch].encode()
            require(fields[0][39:] == b"init@nocturne-virt"
                    and fields[3][39:] == b"ISA:      "+isa
                    and fields[4][39:] == b"Nucleus:  Vesper  "+page+b" KiB pages"
                    and fields[6][39:] == b"Shell:    vesh  serial profile"
                    and fields[10][39:] == b"Selector: 129" and fields[11][39:] == b"Note:     11 bytes"
                    and fields[12][39:] == b"Wallet:   [console:rw | frame:rw]", "stale sysinfo")
            ticks = int(fields[9].split()[-1])
        else:
            state = re.fullmatch(rb"init  ticks=(\d+)\nvscan  ticks=(\d+)  switches=(\d+)"
                                 rb"  preemptions=(\d+)  replies=(\d+)\n", body)
            require(state, f"invalid pulse-top output {body!r}")
            elapsed, _, switches, preemptions, count = map(int, state.groups())
            require(elapsed >= ticks and switches >= 2*count and preemptions <= switches
                    and count == replies, f"invalid timer or IPC statistics {body!r}")
    # Ambiguous prefixes print another prompt. Check their redraw and the
    # mapping transition separately from the one-response-per-line script.
    editing = runner(arch, image, harts, b"prism p\t\x03frame unmap\nframe \t\n"
                     b"vscan x |> vrel --field=\t\x03prism ps-cap\nexit\n")
    require(b"ps-cap pulse-top\nvesh> prism p\ncancelled\n" in editing and
            b"vesh> frame map\n[console:rw | frame:rw]" in editing and
            b"@length @line @offset\nvesh> vscan x |> vrel --field=\ncancelled" in editing,
            f"{arch} choices, cancellation or mapping completion failed")
    # Start through completion, splice Unicode at scalar boundaries, then
    # cancel a second draft. The trailing LF in CRLF belongs to the shell.
    editor = runner(arch, image, harts, b"frame put ab\nfo\t\n\x02X\x19\x1a\x19\x05\n"
                    + "é🌔".encode() + b"\x02\x08\x0fframe show\nfolio\r\nunwanted\x03"
                    b"frame show\nframe unmap\nfolio\nframe map\n")
    require(b"Folio  applied 8 bytes\n" in editor and b"Folio  discarded\n" in editor
            and editor.count(b"frame show\naXb\\x0a\\xf0\\x9f\\x8c\\x94\n") == 2
            and b"Folio  line=2 col=2 bytes=8 undo=0 redo=0\n\\xf0\\x9f\\x8c\\x94<|>\nunwanted" in editor
            and b"folio\nframe unavailable\n" in editor, f"{arch} Folio frame transaction failed")
    doc = b"<h1>Night</h1><p>Read <i>me</i>!</p>"
    reader = runner(arch, image, harts, b'frame put "'+doc+b'"\nlu\t\nlumen 2\nlumen 0\n'
                    b'lumen "https://nocturne.invalid/"\nframe show\nframe unmap\nlumen\nframe map\n'
                    b'frame put "<b>unclosed"\nlumen\nvscan b\n')
    require(b"vesh> lumen\nLumen  frame  page=1/1\n| # Night\n| Read me!\n" in reader
            and b"Lumen  last page=1\n" in reader and b"usage: lumen " in reader
            and b"network unavailable\n" in reader and b"frame show\n"+doc+b"\n" in reader
            and b"lumen\nframe unavailable\n" in reader
            and b"Lumen  unsupported document\nvesh> vscan b\nmatches=1 1\n" in reader,
            f"{arch} Lumen frame, failure or scanner recovery failed")
    print(f"{arch} {len(rows)} serial actions, {replies} worker replies, completion, Folio, Lumen and retirement passed")
    return output


def compile_worker(work, arch, service=None, *, quiet=False):
    package = nullcontext(WORKER)
    if service is not None:
        from guest_service import worker
        package = worker(service)
    with package as source:
        target = TARGETS[arch][1]+"-unknown-linux-gnu"
        compile_object(source, work, "worker", {"run": []}, target, ["Worker"], quiet=quiet)


def build(work, arch, harts, loader, *, disk=False, quiet=False, display=False, network=False,
          service=None, keyboard=False, firmware=False, arm16=False, la57=False, bochs=False):
    require(not arm16 or arch == "aarch64", "16 KiB translation requires aarch64")
    require(1 <= harts <= 4 and (harts == 1 or arch == "riscv64"), "only RV64 supports SMP")
    work.mkdir()
    target = TARGETS[arch][1]+"-unknown-linux-gnu"
    compile_object(USER, work, "bootsh", {"session": ["u64"]}, target, ["InitialTask"], quiet=quiet)
    compile_worker(work, arch, service, quiet=quiet)
    if arch == "riscv64":
        rv64.compile_nucleus(work, quiet=quiet)
    else:
        ports.compile_board(work, arch, quiet=quiet)
    return link_tasks(work, arch, harts, loader, disk=disk, quiet=quiet, display=display, network=network,
                      keyboard=keyboard, firmware=firmware, arm16=arm16, la57=la57, bochs=bochs)


def link_tasks(work, arch, harts, loader, *, disk=False, quiet=False, display=False, network=False,
               keyboard=False, firmware=False, arm16=False, la57=False, bochs=False):
    require(not bochs or arch == "x86_64", "Bochs requires x86-64")
    require(not firmware or arch == "x86_64", "the UEFI port requires x86-64")
    require(not la57 or arch == "x86_64", "LA57 requires x86-64")
    require(not arm16 or arch == "aarch64", "16 KiB translation requires aarch64")
    module = work/"bootsh.o"
    if display:
        _, size = terminal_boot.user(work, arch, loader, module, USER/"task.c", quiet=quiet)
    else:
        _, size = capsule(work, arch, module, loader, [ABI/"runtime.c", USER/"task.c"], name="user")
    _, peer = capsule(work, arch, work/"worker.o", loader, [ABI/"runtime.c", WORKER/"task.c"], name="worker")
    init = pair(work)
    image = work/"board.elf"
    if arch == "riscv64":
        rv64.link(work, harts, init, image, disk=disk, text=size, peer=peer, display=display, network=network,
                  keyboard=keyboard)
    else:
        image = ports.link(work, arch, image, work/"board.o", False, init, size, peer,
                           disk=disk, display=display, network=network, keyboard=keyboard, firmware=firmware,
                           arm16=arm16, la57=la57, bochs=bochs)
    kernel = machine_image.inspect(work, arch, image)
    if not quiet:
        print(f"{arch} admitted {kernel} kernel, {size} client and {peer} worker code bytes", file=sys.stderr)
    return image


def launcher_script(arch, command, *, keyboard=False, display=False):
    args = list(command)
    args[0] = "qemu-system-"+arch
    if keyboard:
        args[-2:-2] = keyboard_device(arch)
    script = '#!/bin/sh\nset -eu\ncd -P "$(dirname "$0")"\n'
    launch = shlex.join(args)
    if display:
        script += 'set --\nif [ "${NOCTURNE_HEADLESS:-0}" = 1 ]; then set -- -display none; fi\n'
        launch += ' "$@"'
    if arch == "x86_64":
        script += 'status=0\n'+launch+' || status=$?\ntest "$status" = 33\n'
    else:
        script += 'exec '+launch+'\n'
    return script


def translation_files(work, folder, loader, arch):
    # Reuse both admitted tasks unchanged, including a custom worker.
    require(arch in ("aarch64", "x86_64"), "unsupported translation variant")
    arm = arch == "aarch64"
    variant = "16k" if arm else "la57"
    size, peer = (loader.call("capsule", TARGETS[arch][0], (work/f"{name}.elf").read_bytes())
                  for name in ("user", "worker"))
    require(size and peer, "invalid translation variant client or worker")
    elf = work/f"board-{variant}.elf"
    image = ports.link(work, arch, elf, work/"board.o", False, pair(work), size, peer,
                       arm16=arm, la57=not arm)
    machine_image.inspect(work, arch, image)
    trace = session_test(arch, image, 1)
    marker = b"Translation  TG0=16KiB  TTBR0=48bit\n" if arm else b"Nocturne  x86-64  IDT  PML5\n"
    require(marker in trace, "unexpected translation mode")
    files = []
    for source in sorted({elf, image}):
        files.append(folder/source.name)
        shutil.copyfile(source, files[-1])
    log = folder/f"session-{variant}.txt"
    log.write_bytes(trace)
    launcher = folder/f"boot-{variant}.sh"
    launcher.write_text(launcher_script(arch, command(arch, image.name, 1)))
    launcher.chmod(0o755)
    return [*files, log, launcher]


def export(work, folder, arch, image, harts, transcript, loader, *, display=False, keyboard=False):
    require(not keyboard or display, "keyboard requires a display")
    folder.mkdir(exist_ok=True, parents=True)
    files = []
    for source in sorted({work/"board.elf", work/"user.elf", work/"worker.elf", image}):
        files.append(folder/source.name)
        shutil.copyfile(source, files[-1])
    (folder/"session.txt").write_bytes(transcript)
    files.append(folder/"session.txt")
    if arch in ("aarch64", "x86_64") and not display:
        files.extend(translation_files(work, folder, loader, arch))
    if arch == "aarch64" and not display:
        import apple_payload
        files.extend(apple_payload.portable(work, folder, loader))
    # Ship a launcher with a relative image and the exact linked hart count.
    # Keep the compiler host's QEMU overrides out of the published script.
    args = command(arch, image.name, harts)
    args[0] = "qemu-system-"+arch
    if display:
        args = terminal_boot.arguments(args, show=True)
        files.append(folder/"FONT.txt")
        shutil.copyfile(terminal_boot.TERMINAL/"data/FONT.txt", files[-1])
    for path in volume_boot.portable(work, loader, harts, args, arch=arch, display=display, keyboard=keyboard):
        files.append(folder/path.name)
        shutil.copyfile(path, files[-1])
        if path.name == "volume.py":
            files[-1].chmod(0o755)
    launcher = folder/"boot.sh"
    launcher.write_text(launcher_script(arch, args, keyboard=keyboard, display=display))
    launcher.chmod(0o755)
    files.append(launcher)
    (folder/"SHA256SUMS").write_text("".join(
        f"{sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in files))
    print(f"Boot image {folder/image.name}")
    return [*files, folder/"SHA256SUMS"]


def selected(store, arch, harts, commands=None, *, volume=None, writable=False,
             display=False, capture=None, show=False, broker=None, service=None, keyboard=False,
             firmware=False):
    """Hold the profile stable through launch and retire the private boot copy on exit."""
    from astral_machine import Plan, active
    note = None
    if service is not None:
        from service_note import encode
        note = encode(service)
    access = (2 if writable else 1) if volume is not None else 0
    require(not writable or volume is not None, "write access needs an explicit image")
    with store._lock, TemporaryDirectory() as tmp:
        request = Plan(store.arch, harts, access, display or capture is not None,
                       broker.origin if broker is not None else None, note, keyboard=keyboard,
                       firmware=firmware)
        require(arch is None or arch == request.target, "machine target differs from the store")
        data = active(store, request)
        image = Path(tmp)/("nocturne.img" if firmware else request.loader.decode())
        image.write_bytes(data)
        print(f"Astral  generation={store.profiles['system'].current}  "
              f"root={store.package('current').manifest.root.hex()}", file=sys.stderr)
        if firmware:
            from uefi_boot import session
            return session(image, volume, writable, attach, commands)
        return boot(request.target, image, harts, commands, volume=volume, writable=writable,
                    display=request.display, capture=capture, show=show, broker=broker, keyboard=request.keyboard)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=("build", "run", "test"))
    parser.add_argument("arch", choices=TARGETS, nargs="?")
    parser.add_argument("--harts", type=int, choices=range(1, 5), default=1)
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--archive", type=Path, help="export a portable .zip with the selected boards")
    parser.add_argument("--uefi", action="store_true", help="boot x86-64 from a serial UEFI disk with OVMF")
    parser.add_argument("--arm16", action="store_true", help="run the diskless AArch64 16 KiB serial image")
    parser.add_argument("--la57", action="store_true", help="run the x86-64 Multiboot image with PML5")
    parser.add_argument("--bochs", action="store_true", help="build or run serial x86-64 boards with Bochs 3")
    parser.add_argument("--m4", action="store_true", help="build raw T8132 m1n1 payloads with and without SPRR")
    parser.add_argument("--store", type=Path, help="boot the selected, locally reproduced Astral machine")
    parser.add_argument("--service", type=Path, metavar="FILE",
                        help="bind a frame-local Vesh count/sum pipeline to the isolated worker")
    view = parser.add_mutually_exclusive_group()
    view.add_argument("--display", action="store_true",
                      help="grant the shell a display and use a QEMU window with serial keyboard input")
    view.add_argument("--capture", type=Path, help="save the final guest prompt to a new PNG, then exit")
    parser.add_argument("--keyboard", action="store_true",
                        help="also accept keys from the QEMU window (requires --display)")
    net = parser.add_mutually_exclusive_group()
    net.add_argument("--net-origin", action="append", help="grant one public HTTPS origin to the private guest broker")
    net.add_argument("--local-origin", action="append", help="grant one literal loopback HTTP(S) origin")
    parser.add_argument("--volume", type=Path, help="attach a read-only Oxbow image to run")
    parser.add_argument("--write-volume", action="store_true",
                        help="grant the guest shell write access to the specified --volume")
    args = parser.parse_args()
    if args.bochs:
        if (args.mode not in ("build", "run") or args.arch not in (None, "x86_64") or args.uefi or args.store
                or args.display or args.capture or args.keyboard or args.net_origin or args.local_origin
                or args.volume):
            parser.error("--bochs requires build or run x86_64 without firmware, device grants or store")
        if args.mode == "build" and args.service:
            parser.error("Bochs exports include the standard worker")
        args.arch = "x86_64"
    if args.la57:
        if args.mode != "run" or args.arch not in (None, "x86_64") or args.uefi or args.store:
            parser.error("--la57 requires run x86_64 without firmware or store")
        args.arch = "x86_64"
    if args.m4:
        if (args.mode != "build" or args.arch not in (None, "aarch64") or args.arm16
                or args.uefi or args.store or args.display or args.capture or args.keyboard
                or args.net_origin or args.local_origin or args.volume or args.archive):
            parser.error("--m4 requires build aarch64 without device grants, store or archive")
        args.arch = "aarch64"
    if args.arm16:
        if (args.mode != "run" or args.arch not in (None, "aarch64") or args.uefi or args.store
                or args.display or args.capture or args.keyboard or args.net_origin or args.local_origin
                or args.volume):
            parser.error("--arm16 requires run aarch64 without device grants or store")
        args.arch = "aarch64"
    if args.uefi and (args.arch not in (None, "x86_64") or args.display or args.capture
                      or args.keyboard or args.net_origin or args.local_origin):
        parser.error("--uefi requires a serial x86_64 build without network grants")
    if args.keyboard and not args.display:
        parser.error("--keyboard requires --display")
    service = None
    if args.service is not None:
        from guest_service import reduction
        try:
            with args.service.open("rb") as source:
                service = reduction(source.read(65537))
        except OSError:
            parser.error("cannot read service")
        except ValueError as exc:
            parser.error(str(exc))
    broker = None
    if args.net_origin is not None or args.local_origin is not None:
        if args.mode != "run":
            parser.error("network grants require run")
        from guest_network import grant, requested
        try:
            site = requested(args.net_origin, args.local_origin)
            broker = grant(site, local=args.local_origin is not None)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
    if args.capture and (args.mode != "run" or args.capture.suffix.lower() != ".png"):
        parser.error("--capture requires run and a new .png path")
    if args.store and args.mode != "run":
        parser.error("--store requires run")
    if args.archive and (args.mode == "run" or args.archive.suffix.lower() != ".zip"):
        parser.error("--archive requires build or test and a .zip path")
    if args.write_volume and args.volume is None:
        parser.error("--write-volume requires --volume")
    if args.volume is not None and args.mode != "run":
        parser.error("--volume requires run")
    if args.harts > 1 and args.arch != "riscv64":
        parser.error("select riscv64 for multiple harts")
    if args.mode == "run" and args.output:
        parser.error("use build to export a boot image")
    if args.uefi and not args.store:
        import uefi
        try:
            uefi.execute(args, service)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            parser.error(str(exc))
        return
    if args.store:
        from astral_store import Store
        try:
            with Store(args.store) as store:
                result = selected(store, args.arch, args.harts, volume=args.volume, writable=args.write_volume,
                                  display=args.display, capture=args.capture, show=args.display, broker=broker,
                                  service=service, keyboard=args.keyboard, firmware=args.uefi)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            parser.error(str(exc))
        if result:
            sys.stdout.buffer.write(result)
        return
    targets = [args.arch] if args.arch else (["riscv64"] if args.mode == "run" else TARGETS)
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        loader = Library(ROOT/"astral/loader", base, "check", {"capsule": ["u64", "bytes"]},
                         quiet=args.mode == "run")
        images = {}
        for arch in targets:
            work = base/arch
            disk = ("volume-rw" if args.write_volume else "volume-ro") if args.volume is not None else False
            display = args.display or args.capture is not None
            image = build(work, arch, args.harts, loader, disk=disk, quiet=args.mode == "run",
                          display=display and args.mode != "test",
                          keyboard=args.keyboard and args.mode != "test",
                          network=broker is not None, service=service, arm16=args.arm16,
                          la57=args.la57, bochs=args.bochs)
            if args.mode == "run":
                try:
                    if args.bochs:
                        from bochs_boot import console
                        console(work, image, la57=args.la57)
                        return
                    result = boot(arch, image, args.harts, volume=args.volume, writable=args.write_volume,
                                  display=display, show=args.display, capture=args.capture, broker=broker,
                                  keyboard=args.keyboard)
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    parser.error(str(exc))
                if result:
                    sys.stdout.buffer.write(result)
                continue
            verify_abi(work, arch)
            if args.bochs:
                import bochs_boot
                bochs_boot.export(work, image, loader, args.output, args.archive)
                return
            if args.m4:
                import apple_payload
                folder = (args.output or ROOT/"build/m4")/arch
                apple_payload.export(work, folder, loader)
                return
            if args.mode == "test":
                from test_network_boot import test as test_broker
                from test_service_boot import test as test_service
                test_service(work, arch, args.harts, loader, boot, compile_worker, link_tasks)
                paired.test(work, arch, args.harts, loader, boot, command)
                test_broker(work, arch, args.harts, loader, boot, link_tasks)
                volume_boot.test(work, loader, command, RETIRED, arch=arch)
                volume_boot.read_session(work, loader, args.harts, boot, arch=arch)
                volume_boot.write_session(work, loader, args.harts, boot, arch=arch)
                volume_boot.failure_session(work, loader, args.harts, command, RETIRED, arch=arch)
            if args.mode == "test" or not display:
                transcript = session_test(arch, image, args.harts)
            if args.mode == "test":
                # Keep the serial boards for the disk handoff. Reuse only
                # checked Vesper objects for a fresh pair of user capsules.
                screen = work/"graphical"
                screen.mkdir()
                for name in ("bootsh", "worker", "rv64" if arch == "riscv64" else "board"):
                    for suffix in (".o", ".json"):
                        shutil.copyfile(work/(name+suffix), screen/(name+suffix))
                keys = args.keyboard or not display
                graphical = link_tasks(screen, arch, args.harts, loader, display=True, keyboard=keys)
                trace = terminal_boot.check(arch, command(arch, graphical, args.harts), PROMPT, RETIRED,
                                            keyboard=keys)
                if display:
                    work, image, transcript = screen, graphical, trace
            elif display:
                transcript = terminal_boot.check(arch, command(arch, image, args.harts), PROMPT, RETIRED,
                                                 keyboard=args.keyboard)
            if args.mode == "build" or args.output or args.archive:
                destination = ROOT/("build/display" if display else "build/console")
                folder = (args.output or destination)/arch
                images[arch] = export(work, folder, arch, image, args.harts, transcript, loader, display=display,
                                      keyboard=args.keyboard)
        if args.mode == "test" and args.arch is None:
            volume_boot.interchange(base, boot)
        if args.archive:
            print(f"{pack(args.archive, images)}  {args.archive}")


if __name__ == "__main__":
    main()

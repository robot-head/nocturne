"""Build and exercise an unprivileged, serial Vesh session on Nocturne."""
import argparse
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
from capsule import TARGETS, capsule
from native import Library, compile_object
import paired
import ports
import rv64
from rv64 import ROOT, SPLASH, require

USER = ROOT/"services/vesh/console"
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


def boot(arch, image, harts, commands=None):
    # Use a pipe for a scripted run. An interactive run hands the TTY to
    # QEMU directly, with signal processing disabled on the serial input.
    if commands is None and not sys.stdin.isatty():
        commands = sys.stdin.buffer.read(65537)
    if commands is not None:
        require(len(commands) <= 65536, "serial input exceeds 64 KiB")
        if not commands.endswith((b"\r", b"\n")):
            commands += b"\n"
        result = subprocess.run(command(arch, image, harts), input=commands+b"exit\n",
                                stdout=subprocess.PIPE, timeout=90)
    else:
        result = subprocess.run(command(arch, image, harts))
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


def session_test(arch, image, harts):
    check_marks()
    note = b"day | night"
    # Keep commands in one stream to exercise UART backpressure, quoting,
    # CRLF, cancellation, rejected input and transitions between mappings.
    rows = [
        (b"prism ps-cap\r\n", b"init  selector=129 [console:rw | frame:rw]\n"),
        (b'frame put "day | night"\n', b"11 bytes written\n"),
        (b"prism sysinfo\n", None),
        (b"frame unmap\n", b"[console:rw | frame:unmapped]\n"),
        (b"frame show\n", b"frame unavailable\n"),
        (b"frame put empty\n", b"frame unavailable\n"),
        (b"prism ps-cap\n", b"init  selector=129 [console:rw | frame:unmapped]\n"),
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
        (b"prism pulse-top\n", None),
        (b"frame scrub\n", b"4096 bytes cleared\n"),
        (b"frame show\n", b"\n"),
        (b"frame unmap\n", b"[console:rw | frame:unmapped]\n"),
        (b"exit\n", RETIRED),
    ]
    output = boot(arch, image, harts, b"".join(c for c, _ in rows))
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
            require(fields[3][39:] == b"ISA:      "+LABEL[arch].encode()
                    and fields[10][39:] == b"Selector: 129" and fields[11][39:] == b"Note:     11 bytes"
                    and fields[12][39:] == b"Wallet:   [console:rw | frame:rw]", "stale sysinfo")
            ticks = int(fields[9].split()[-1])
        else:
            require(re.fullmatch(rb"init  ticks=[0-9]+\n", body) and
                    int(body.split(b"=")[1]) >= ticks, "invalid timer reading")
    print(f"{arch} {len(rows)} serial actions, remapping and donation retirement passed")
    return output


def build(work, arch, harts, loader):
    require(1 <= harts <= 4 and (harts == 1 or arch == "riscv64"), "only RV64 supports SMP")
    work.mkdir()
    module = compile_object(USER, work, "bootsh", {"session": ["u64"]},
                            TARGETS[arch][1]+"-unknown-linux-gnu", ["InitialTask"])
    init, size = capsule(work, arch, module, loader, [USER/"task.c"], name="user")
    image = work/"board.elf"
    if arch == "riscv64":
        rv64.compile_nucleus(work)
        rv64.link(work, harts, init, image, text=size)
    else:
        board = ports.compile_board(work, arch)
        image = ports.link(work, arch, image, board, False, init, size)
    print(f"{arch} admitted {size} bytes of user code", file=sys.stderr)
    return image


def export(work, folder, arch, image, harts, transcript):
    folder.mkdir(exist_ok=True, parents=True)
    files = []
    for source in sorted({work/"board.elf", work/"user.elf", image}):
        files.append(folder/source.name)
        shutil.copyfile(source, files[-1])
    (folder/"session.txt").write_bytes(transcript)
    files.append(folder/"session.txt")
    # Ship a launcher with a relative image and the exact linked hart count.
    # Keep the compiler host's QEMU overrides out of the published script.
    args = command(arch, image.name, harts)
    args[0] = "qemu-system-"+arch
    launcher = folder/"boot.sh"
    script = '#!/bin/sh\nset -eu\ncd -P "$(dirname "$0")"\n'
    if arch == "x86_64":
        script += 'status=0\n'+shlex.join(args)+' || status=$?\ntest "$status" = 33\n'
    else:
        script += 'exec '+shlex.join(args)+'\n'
    launcher.write_text(script)
    launcher.chmod(0o755)
    files.append(launcher)
    (folder/"SHA256SUMS").write_text("".join(
        f"{sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in files))
    print(f"Boot image {folder/image.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("build", "run", "test"))
    parser.add_argument("arch", choices=TARGETS, nargs="?")
    parser.add_argument("--harts", type=int, choices=range(1, 5), default=1)
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    if args.harts > 1 and args.arch != "riscv64":
        parser.error("select riscv64 for multiple harts")
    if args.mode == "run" and args.output:
        parser.error("use build to export a boot image")
    targets = [args.arch] if args.arch else (["riscv64"] if args.mode == "run" else TARGETS)
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        loader = Library(ROOT/"astral/loader", base, "check", {"capsule": ["u64", "bytes"]})
        for arch in targets:
            work = base/arch
            image = build(work, arch, args.harts, loader)
            if args.mode == "run":
                result = boot(arch, image, args.harts)
                if result:
                    sys.stdout.buffer.write(result)
                continue
            if args.mode == "test":
                verify_abi(work, arch)
                paired.test(work, arch, args.harts, loader, boot)
            transcript = session_test(arch, image, args.harts)
            if args.mode == "build" or args.output:
                export(work, (args.output or ROOT/"build/console")/arch, arch,
                       image, args.harts, transcript)


if __name__ == "__main__":
    main()

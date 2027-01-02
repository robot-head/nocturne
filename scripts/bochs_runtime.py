"""Run the Nocturne x86-64 board with Bochs 3. Requires Python 3.11 on Linux."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import pty
import select
import selectors
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import termios
from time import monotonic
import tty

MIB = 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def machine(work, timeout, checkpoint, *, serial_limit=4*MIB):
    # The term plugin needs a terminal even when it has no human input.
    # Drain that separate channel without sending escape codes to the user.
    bochs = shutil.which(os.environ.get("BOCHS", "bochs-bin"))
    require(bochs, "install Bochs 3 with the term plugin or set BOCHS to bochs-bin")
    # A directory can serve multiple sequential profiles. A previous
    # shutdown or serial prompt is never evidence for the current boot.
    log = work/"vm.log"
    log.write_bytes(b"")
    if (work/"serial").exists():
        (work/"serial").write_bytes(b"")
    master, slave = pty.openpty()
    try:
        termios.tcsetwinsize(slave, (25, 80))
        with subprocess.Popen([os.path.abspath(bochs), "-q", "-f", "bochsrc"], cwd=work,
                              env=dict(os.environ, TERM="xterm"), start_new_session=True,
                              stdin=slave, stdout=slave, stderr=slave) as proc:
            try:
                deadline = monotonic() + timeout if timeout is not None else None
                with selectors.DefaultSelector() as poll:
                    poll.register(master, selectors.EVENT_READ)
                    while proc.poll() is None:
                        checkpoint()
                        left = deadline - monotonic() if deadline is not None else 0.05
                        if left <= 0:
                            raise TimeoutError("Bochs guest timed out")
                        if poll.select(min(0.05, left)):
                            os.read(master, 65536)
                        for path in (work/"serial", work/"vm.log"):
                            if path.exists():
                                limit = serial_limit if path.name == "serial" else 4*MIB
                                require(path.stat().st_size <= limit, "Bochs output exceeds limit")
            finally:
                if proc.poll() is None:
                    proc.kill()
        # Bochs reports the emulator shutdown port as a fatal event.
        require(proc.returncode in (0, 1) and log.is_file() and log.stat().st_size <= 4*MIB
                and b"Shutdown port: shutdown requested" in log.read_bytes(),
                "Bochs did not shut down through Nocturne")
    finally:
        os.close(master)
        os.close(slave)


def configure(work, cpu, channel):
    (work/"bochsrc").write_text(f"""config_interface: textconfig
display_library: term
memory: guest=128, host=128, block_size=8192
cpu: model={cpu}, count=1, ips=10000000, reset_on_triple_fault=0
clock: sync=none
romimage: file=reset.bin, address=0xffff0000
vgaromimage: file=$BXSHARE/VGABIOS-lgpl-latest
optramimage1: file=board.bin, address=0x100000
com1: enabled=1, {channel}
log: vm.log
panic: action=fatal
error: action=report
info: action=ignore
debug: action=ignore
""")


def console(work, prompt, retired, *, la57=False, commands=None):
    cpu = "sapphire_rapids" if la57 else "corei7_haswell_4770"
    live = commands is None
    source = sys.stdin.fileno() if live else None
    master, slave = pty.openpty()
    previous = None
    try:
        tty.setraw(slave)
        os.set_blocking(master, False)
        configure(work, cpu, "mode=term, dev="+os.ttyname(slave))
        if live and os.isatty(source):
            previous = termios.tcgetattr(source)
            tty.setraw(source, termios.TCSANOW)
        carriage = previous is not None and sys.stdout.isatty()
        pending = bytearray() if live else bytearray(commands+b"exit\n")
        output = bytearray()
        ready = False
        eof = False

        def transfer():
            nonlocal ready, eof
            while True:
                try:
                    data = os.read(master, 65536)
                except BlockingIOError:
                    break
                if not data:
                    break
                output.extend(data)
                if live:
                    sys.stdout.buffer.write(data.replace(b"\n", b"\r\n") if carriage else data)
                    sys.stdout.buffer.flush()
                    del output[:-4096]
                else:
                    require(len(output) <= 4*1024*1024, "Bochs serial limit exceeded")
                if prompt in output:
                    ready = True
            if not ready:
                return
            if live and not eof and not pending and select.select([source], [], [], 0)[0]:
                chunk = os.read(source, 1024)
                if not chunk:
                    eof = True
                    chunk = b"\nexit\n"
                pending.extend(chunk)
            if pending:
                try:
                    n = os.write(master, pending)
                    del pending[:n]
                except BlockingIOError:
                    pass

        machine(work, None if live else 120, transfer)
        transfer()
        require(output.endswith(retired), "Bochs console did not retire")
        return bytes(output)
    finally:
        if previous is not None:
            termios.tcsetattr(source, termios.TCSANOW, previous)
        os.close(master)
        os.close(slave)


def main(digests, prompt, retired):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("--la57", action="store_true", help="Sapphire Rapids with PML5 and CET")
    args = cli.parse_args()
    board = "board-la57.bin" if args.la57 else "board.bin"
    folder = Path(__file__).resolve().parent
    try:
        # Copy the checked bytes rather than reopening a mutable source
        # file in Bochs. Neither bochsrc nor the logs touch the download.
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            for name, target in (("reset.bin", "reset.bin"), (board, "board.bin")):
                with (folder/name).open("rb") as stream:
                    data = stream.read(6*MIB+1)
                require(sha256(data).hexdigest() == digests[name], f"changed Bochs image {name}")
                (work/target).write_bytes(data)
            console(work, prompt, retired, la57=args.la57)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        cli.exit(1, f"nocturne: {exc}\n")

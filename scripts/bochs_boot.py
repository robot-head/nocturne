"""Serial x86-64 Nucleus in Bochs, with one private PTY for COM1."""
import os
import pty
import select
import subprocess
import sys
import termios
import tty

from guest_vmx import BOARD, machine
from rv64 import require, zig


def configure(work, image, cpu, channel):
    require(image.parent == work and image.name == "board.bin", "unexpected Bochs image")
    subprocess.run([*zig(), "cc", "-target", "x86_64-linux-gnu", "-ffreestanding", "-g0",
                    "-c", BOARD/"reset.S", "-o", work/"reset.o"], check=True)
    subprocess.run([*zig(), "ld.lld", "-m", "elf_x86_64", "-static", "--no-relax",
                    "--oformat", "binary", "-Ttext=0xf0000", work/"reset.o",
                    "-o", work/"reset.bin"], check=True)
    require((work/"reset.bin").stat().st_size == 65536, "wrong PC reset ROM size")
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


def console(work, image, *, la57=False, commands=None):
    from console_boot import PROMPT, RETIRED
    cpu = "sapphire_rapids" if la57 else "corei7_haswell_4770"
    live = commands is None
    source = sys.stdin.fileno() if live else None
    master, slave = pty.openpty()
    previous = None
    try:
        tty.setraw(slave)
        os.set_blocking(master, False)
        configure(work, image, cpu, "mode=term, dev="+os.ttyname(slave))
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
                if PROMPT in output:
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
        require(output.endswith(RETIRED), "Bochs console did not retire")
        return bytes(output)
    finally:
        if previous is not None:
            termios.tcsetattr(source, termios.TCSANOW, previous)
        os.close(master)
        os.close(slave)

"""Prism and Vesh share one checked plan, typed data lane and Chorus control session."""
import argparse
from contextlib import ExitStack, contextmanager
import mmap
import os
from pathlib import Path
import select
import shutil
import stat
import sys
import tempfile

from conduit import DataLane, Operation, ROOT, Session, viewport
from identity import add_grants, login, open_wallet
from prism_schema import CliDiag
from prism_services import Services
from prism_stream import Terminal, encode
from vesh_complete import candidates, interactive as install_completer
from vesh_history import History
from vesh_plan import Compiler
from vesh_runtime import Runtime, guide


def resize(session):
    columns, rows = shutil.get_terminal_size()
    session.request(Operation.RESIZE, viewport(min(columns, 8192), min(rows, 8192)))


class Invocation(argparse.ArgumentParser):
    def error(self, message):
        # argparse's default message can contain values of rejected secret flags.
        self.exit(2, f"{self.prog}: invalid invocation, see --help\n")


class Input:
    """Map regular-file stdin or spool one stream into a private anonymous file."""
    def __init__(self, stack, disabled=False):
        self.stack = stack
        self.disabled = disabled
        self.spool = None

    def read_for(self, check):
        if self.disabled or sys.stdin.isatty():
            return b""
        fd = sys.stdin.fileno()
        info = os.fstat(fd)
        if stat.S_ISREG(info.st_mode) and info.st_size and os.lseek(fd, 0, os.SEEK_CUR) == 0:
            return self.stack.enter_context(mmap.mmap(fd, 0, access=mmap.ACCESS_READ))
        if self.spool is None:
            self.spool = self.stack.enter_context(tempfile.TemporaryFile())
        while True:
            check()
            if not select.select([fd], [], [], 0.025)[0]:
                continue
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            self.spool.write(chunk)
        if self.spool.tell() == 0:
            return b""
        self.spool.flush()
        return self.stack.enter_context(mmap.mmap(self.spool.fileno(), 0, access=mmap.ACCESS_READ))


def options(name):
    parser = Invocation(prog=name, allow_abbrev=False)
    add_grants(parser)
    parser.add_argument("--machine", action="store_true", help="emit JSON records and diagnostics")
    return parser


@contextmanager
def host(args, *, shell, script_stdin=False):
    with ExitStack() as stack:
        wallet = stack.enter_context(open_wallet(args))
        lane = stack.enter_context(DataLane())
        session = stack.enter_context(Session())
        resize(session)
        terminal = Terminal(lane, sys.stdout.buffer, sys.stderr.buffer, machine=args.machine)
        # Dynamic input leases belong to a nested stack so workers always
        # quiesce before their last mapping is released.
        io = stack.enter_context(ExitStack())
        history = History(args.history) if shell else None
        services = Services(stack, args)
        runtime = stack.enter_context(Runtime(wallet, terminal, shell=shell, history=history, services=services,
                                              stdin=Input(io, disabled=script_stdin)))
        yield runtime, terminal, session


def prism(argv):
    parser = options("prism")
    parser.epilog = guide(None).decode()
    parser.formatter_class = argparse.RawDescriptionHelpFormatter
    # Keep TOOL and its arguments in a single remainder so argparse
    # preserves a literal "--" immediately following the tool name.
    parser.add_argument("command", nargs=argparse.REMAINDER, metavar="TOOL",
                        help="tool name, sysinfo or help")
    args = parser.parse_args(argv)
    if not args.command:
        parser.error("expected a tool")
    tool, *arguments = args.command
    with host(args, shell=False) as (runtime, terminal, _):
        try:
            program = Compiler(runtime.wallet).direct(tool, arguments)
            runtime.execute(program)
        except CliDiag as err:
            terminal.error(err)
            return 2
    return 0


def prompt(runtime, terminal, session):
    install_completer(runtime, terminal)
    status = 0
    while True:
        with session:
            while not runtime.exit:
                try:
                    resize(session)
                    terminal.text(f"vesh {runtime.wallet.badge()} > ".encode())
                    runtime.run(input())
                    status = 0
                except EOFError:
                    return status
                except KeyboardInterrupt:
                    session.request(Operation.ATTENTION)
                    terminal.text(b"\n")
                    status = 130
                    break
                except CliDiag as err:
                    terminal.error(err)
                    status = 2
            else:
                return status
        # Attention permits only CLOSE on the old channel. The next
        # prompt gets a fresh channel while the shell bindings survive.
        session = Session(*session.dimensions)


def vesh(argv):
    if argv[:1] == ["--build"]:
        from vesh_build import command
        return command(argv[1:])
    if argv[:1] == ["--sync-history"]:
        from history_sync import command
        return command(argv[1:])
    parser = options("vesh")
    parser.epilog = ("Compile a streaming service with vesh --build FILE -o NEW [--target ARCH] "
                     "[--object] [--verify-reduction]. Synchronize two redacted replicas with "
                     "vesh --sync-history LOCAL PEER.")
    parser.add_argument("--history", metavar="FILE", help="persist redacted command shapes privately")
    parser.add_argument("--login", action="store_true", help="show the login glyph even in a pipe")
    parser.add_argument("--boot", action="store_true", help="also show the serial splash")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--complete", metavar="PREFIX", help="list valid continuations without dispatch")
    mode.add_argument("-c", dest="command", help="execute a Vesh script supplied as a string")
    parser.add_argument("file", nargs="?", help="Vesh source file, or undo GENERATION")
    parser.add_argument("generation", nargs="?", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if (((args.command is not None or args.complete is not None) and args.file is not None)
            or (args.file == "undo") != (args.generation is not None)):
        parser.error("invalid script invocation")
    if args.complete is not None:
        with open_wallet(args) as wallet:
            sys.stdout.buffer.write(encode(candidates(args.complete, wallet)))
        return 0
    script_stdin = args.command is None and args.file in (None, "-")
    interactive = script_stdin and sys.stdin.isatty()
    with host(args, shell=True, script_stdin=script_stdin) as (runtime, terminal, session):
        if args.boot:
            terminal.text((ROOT / "brand/boot.txt").read_bytes())
        if interactive or args.login:
            terminal.text(login(runtime.wallet))
        if interactive:
            return prompt(runtime, terminal, session)
        try:
            if args.file == "undo":
                runtime.execute(Compiler(runtime.wallet).direct("undo", [args.generation]))
            elif args.command is not None:
                runtime.run(args.command)
            elif script_stdin:
                runtime.run(sys.stdin.buffer.read(65537))
            else:
                with Path(args.file).open("rb") as source:
                    runtime.run(source.read(65537))
        except CliDiag as err:
            terminal.error(err)
            return 2
    return 0


def run(main):
    try:
        return main(sys.argv[1:])
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError):
        print(f"{main.__name__}: cannot open session, input or grant", file=sys.stderr)
        return 1

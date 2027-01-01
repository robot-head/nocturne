"""Shared startup and frame routing for the Prism and Vesh front ends."""
import argparse
import shutil
import sys

from conduit import DataLane, Operation, ROOT, Session, viewport, write_text
from identity import add_grants, login, open_wallet, sysinfo


def resize(session):
    columns, rows = shutil.get_terminal_size()
    session.request(Operation.RESIZE, viewport(min(columns, 8192), min(rows, 8192)))


def prism(argv):
    parser = argparse.ArgumentParser(prog="prism")
    add_grants(parser)
    actions = parser.add_subparsers(dest="command", required=True)
    info = actions.add_parser("sysinfo", help="display the running session and Nocturne build")
    info.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    with open_wallet(args) as wallet, DataLane() as lane, Session() as session:
        resize(session)
        write_text(lane, sysinfo(wallet, machine=args.json), sys.stdout.buffer)
    return 0


def vesh(argv):
    parser = argparse.ArgumentParser(prog="vesh")
    add_grants(parser)
    parser.add_argument("--login", action="store_true", help="show the login glyph even in a pipe")
    parser.add_argument("--boot", action="store_true", help="also show the serial splash")
    parser.add_argument("-c", dest="command", help="run one command")
    args = parser.parse_args(argv)
    interactive = args.command is None and sys.stdin.isatty()
    with open_wallet(args) as wallet, DataLane() as lane, Session() as session:
        resize(session)
        if args.boot:
            write_text(lane, (ROOT / "brand/boot.txt").read_bytes(), sys.stdout.buffer)
        if interactive or args.login:
            write_text(lane, login(wallet), sys.stdout.buffer)
        status = 0
        while True:
            if interactive:
                write_text(lane, f"vesh {wallet.badge()} > ".encode(), sys.stdout.buffer)
            line = args.command if args.command is not None else sys.stdin.readline()
            if not line or line.strip() == "exit":
                return status
            word = line.strip()
            if word in ("prism sysinfo", "prism sysinfo --json"):
                write_text(lane, sysinfo(wallet, machine=word.endswith("--json"), shell=True),
                           sys.stdout.buffer)
                status = 0
            elif word:
                write_text(lane, b"E_COMMAND: unknown Vesh command\n", sys.stderr.buffer)
                status = 2
            if args.command is not None:
                return status


def run(main):
    try:
        return main(sys.argv[1:])
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError) as exc:
        print(f"{main.__name__}: {ascii(str(exc))}", file=sys.stderr)
        return 1

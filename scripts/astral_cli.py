"""Provision a private Astral store and sign a reproducible package input."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

import astral_policy
from astral_manifest import ISA, SLOTS, check, load, mask
from astral_store import Publisher, initialize
from castore import Archive, MAX_READ, encode
from key_service import BUNDLE
from prism_schema import CliDiag
from prism_vault import Vault
from vpkg import write


@contextmanager
def subdirectory(name, parent=None):
    handle = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield handle
    finally:
        os.close(handle)


def capture(fd, remaining, prefix=b""):
    # Explicit host source grant. Never follow a link or read from devices.
    for text in sorted(os.listdir(fd)):
        part = os.fsencode(text)
        path = prefix+part
        info = os.stat(part, dir_fd=fd, follow_symlinks=False)
        check(len(path) <= 4095 and path.count(b"/") < 64)
        if stat.S_ISDIR(info.st_mode):
            with subdirectory(part, fd) as child:
                check(os.path.samestat(info, os.fstat(child)))
                yield path, 13, b""
                yield from capture(child, remaining, path+b"/")
        else:
            check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
            check(info.st_size <= remaining[0], "source exceeds capture budget")
            handle = os.open(part, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=fd)
            with os.fdopen(handle, "rb") as stream:
                check(os.path.samestat(info, os.fstat(handle)))
                data = stream.read(info.st_size+1)
                final = os.fstat(handle)
                check(len(data) == info.st_size and final.st_ctime_ns == info.st_ctime_ns)
            remaining[0] -= len(data)
            yield path, 5 if info.st_mode & stat.S_IXUSR else 1, data


def pack(args):
    if args.command == "policy":
        archive = astral_policy.build(args.slot, "policy-"+args.preference+"-v1", args.arch)
    elif args.source is not None:
        with subdirectory(args.source) as root:
            archive = Archive(encode(capture(root, [MAX_READ])))
    else:
        raw = sys.stdin.buffer.read(MAX_READ+1)
        check(len(raw) <= MAX_READ)
        archive = Archive(raw)
    package = load(archive)
    package.verify_files(archive)
    with Vault(args.vault) as vault:
        write(sys.stdout.buffer, archive, vault, args.key, args.stamp)


def provision(args):
    policy = mask(args.allow)
    publishers = []
    for source in args.publisher:
        with Path(source).open("rb") as stream:
            public = stream.read(BUNDLE+1)
        publishers.append(Publisher(public, policy))
    initialize(args.store, publishers, policy=policy, arch=args.arch)
    print(json.dumps(dict(arch=args.arch, ceiling=args.allow, publishers=len(publishers))))


def main(argv):
    parser = argparse.ArgumentParser(prog="astral", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="create a new owner-only generation store")
    init.add_argument("store")
    init.add_argument("--publisher", action="append", required=True, metavar="PUBLIC")
    init.add_argument("--allow", action="append", default=[], metavar="CAPABILITY")
    init.add_argument("--arch", choices=sorted(ISA), default="rv64")
    build = commands.add_parser("pack", help="sign a Castore stream or an explicit directory")
    build.add_argument("--source", help="read an explicit host directory instead of Castore stdin")
    policy = commands.add_parser("policy", help="build and sign a fixed Vesper policy model")
    policy.add_argument("--slot", choices=sorted(SLOTS), required=True)
    policy.add_argument("--preference", choices=("baseline", "ranked"), required=True)
    policy.add_argument("--arch", choices=sorted(ISA), default="rv64")
    for child in (build, policy):
        child.add_argument("--vault", required=True)
        child.add_argument("--key", required=True)
        child.add_argument("--stamp", type=int, default=0, help="unsigned provenance timestamp")
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            provision(args)
        else:
            pack(args)
        return 0
    except (ValueError, OSError, CliDiag, subprocess.SubprocessError):
        print("astral: invalid grant, package, publisher or store", file=sys.stderr)
        return 2

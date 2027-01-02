"""Read the supplied mark from the two reference cards. Derive every field anew."""
from contextlib import contextmanager
import json
import os
import platform
import pwd
import re
import tomllib

from oxbow import Volume
from rv64 import ROOT
from wallet import DIRECTORY, RO, RW, Right, Wallet


def identity(text):
    return re.sub(r"[^a-zA-Z0-9_.-]", "_", text)[:64] or "local"


def version():
    package = tomllib.loads((ROOT / "nucleus/Loom.toml").read_text())["package"]
    return identity(package["version"])


def account():
    try:
        user = pwd.getpwuid(os.getuid()).pw_name
    except KeyError:
        user = str(os.getuid())
    return identity(user) + "@" + identity(platform.node())


def proof_status(policies=()):
    # An installed checker alone provides no evidence about this system.
    if policies:
        return "Logos42 + Lean on "+", ".join(policies)
    return "Logos42: no live attestation"


def login(wallet):
    lines = (ROOT / "brand/login.txt").read_text().splitlines()
    glyph = [row[:17].rstrip() for row in lines]
    glyph[1] = glyph[1].ljust(19) + f"Nocturne {version()} [{proof_status()}]"
    glyph[2] = glyph[2].ljust(19) + f"vesh @ {identity(platform.node())}  •  wallet {wallet.badge()}"
    return ("\n" + "\n".join(glyph) + "\n\n").encode()


def facts(wallet, *, tools=(), shell=False, packages=None, policies=(),
          desktop=None, browser=None, ide=None):
    source = ROOT / "nucleus/src"
    lines = sum(len(p.read_bytes().splitlines()) for p in source.rglob("*.ves"))
    status = "no store mounted" if packages is None else f"{packages} installed"
    return {
        "account": account(),
        "OS": f"Nocturne {version()} (Modal Framekernel, host adapter)",
        "ISA": f"{identity(platform.machine())} host | RV64, AArch64, x86_64 targets",
        "Nucleus": f"{lines:,} Vesper source lines in nucleus/src",
        "Proofs": proof_status(policies),
        "Shell": ("vesh + " if shell else "") + "Conduit (Chorus MemoryNet)",
        "CoreCLI": f"Prism ({len(tools)} tools + sysinfo)" if tools else "Prism sysinfo",
        "Packages": f"Astral ({status})",
        "Desktop": desktop or "VesperGlass (not connected)",
        "Browser": browser or "Lumen (not connected)",
        "IDE": ide or "Atelier / Folio (not connected)",
        "Wallet": wallet.badge(),
    }


def sysinfo(wallet, *, machine=False, **context):
    fields = facts(wallet, **context)
    if machine:
        return (json.dumps(fields, ensure_ascii=True) + "\n").encode()
    mark = (ROOT / "brand/sysinfo.txt").read_text().splitlines()
    title = fields.pop("account")
    values = [title, "="*len(title), *(f"{k+':':10}{v}" for k, v in fields.items())]
    return "".join(f"{row[:39]}{value}\n" for row, value in zip(mark, values, strict=True)).encode()


def add_grants(parser):
    parser.add_argument("--net-origin", action="append", metavar="ORIGIN",
                        help="allow one exact public HTTPS origin")
    parser.add_argument("--local-origin", action="append", metavar="ORIGIN",
                        help="allow an explicit test origin on 127.0.0.1 or [::1]")
    parser.add_argument("--http3", action="append", metavar="ORIGIN",
                        help="use HTTP/3 for an already granted HTTPS origin")
    parser.add_argument("--credential-url", action="append", metavar="URL",
                        help="allow a secret bearer at one exact granted HTTPS URL")
    parser.add_argument("--allow-frame", action="append", nargs=2, metavar=("ORIGIN", "URL"),
                        help="allow one exact cross-origin iframe within the origin grants")
    parser.add_argument("--grafts", metavar="DIR", help="install policy grafts in this Astral store")
    parser.add_argument("--store", metavar="DIR", help="delegate an initialized Astral store")
    parser.add_argument("--devbox", nargs=3, metavar=("PROJECT", "STORE", "KERNEL"),
                        help="delegate one pinned Crucible Linux devbox")
    parser.add_argument("--devbox-stage2", action="store_true",
                        help="require Nocturne stage 2 for --devbox commands")
    parser.add_argument("--vault", metavar="DIR", help="delegate a private Vault directory")
    parser.add_argument("--admin", action="store_true", help="allow narrowing the session wallet")
    parser.add_argument("--sys", action="store_true", help="inspect this session's task ledger")
    parser.add_argument("--trace", action="store_true", help="record and read this session's span ring")
    parser.add_argument("--image", help="Oxbow image containing the granted directory")
    parser.add_argument("--cwd", help="non-root directory within that image")
    parser.add_argument("--write", action="store_true", help="allow file creation and replacement")
    parser.add_argument("--unlink", action="store_true", help="also allow removal and moves")


@contextmanager
def open_wallet(args):
    services = Right(0)
    if getattr(args, "devbox_stage2", False) and not getattr(args, "devbox", None):
        raise ValueError("--devbox-stage2 requires --devbox")
    if getattr(args, "net_origin", None) or getattr(args, "local_origin", None):
        services |= Right.NETWORK
    if getattr(args, "store", None):
        services |= Right.STORE
    if getattr(args, "devbox", None):
        services |= Right.DEVBOX
    if getattr(args, "grafts", None):
        services |= Right.GRAFT
    if getattr(args, "vault", None):
        services |= Right.KEY
    if getattr(args, "admin", False):
        services |= Right.ADMIN
    if getattr(args, "sys", False):
        services |= Right.SYSSTAT
    if getattr(args, "trace", False):
        services |= Right.TRACE
    if args.image is None:
        if args.cwd is not None or args.write or args.unlink:
            raise ValueError("--cwd, --write and --unlink require an image")
        yield Wallet(services)
        return
    if not args.cwd or args.unlink and not args.write:
        raise ValueError("supply --cwd with --image, and --write with --unlink")
    mask = DIRECTORY if args.unlink else RW if args.write else RO
    with Volume(args.image) as image:
        yield Wallet.attach(image, args.cwd, mask | services)

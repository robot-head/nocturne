"""Provision a private Astral store and sign a reproducible package input."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

import astral_machine
import astral_policy
from astral_manifest import ISA, SLOTS, caps, check, load, mask
from astral_store import Publisher, Store, initialize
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
    if args.command == "oci-import":
        from aegis_oci import imported
        archive = imported(args)
    elif args.command == "firmware":
        from astral_firmware import build
        with subdirectory(args.source) as source:
            archive = build(source, args.target, args.release)
    elif args.command == "machine":
        from guest_network import requested
        site = requested(args.net_origin, args.local_origin)
        service = None
        if args.service is not None:
            check(args.from_source, "compiled services require a fresh source build")
            from guest_service import reduction
            from service_note import encode as describe
            with args.service.open("rb") as source:
                service = describe(reduction(source.read(65537)))
        plan = astral_machine.Plan(args.arch, args.harts, astral_machine.GRANTS.index(args.access),
                                   args.display, site, service, keyboard=args.keyboard, firmware=args.uefi)
        if args.from_source:
            archive = astral_machine.build_local(plan)
        else:
            with subdirectory(args.images) as directory:
                archive = astral_machine.build(directory, plan)
    elif args.command == "policy":
        archive = astral_policy.build(args.slot, "policy-"+args.preference+"-v1", args.arch)
    elif args.command == "wasm":
        from astral_wasm import build
        from wasm_integer import MAX_BYTES
        from wasm_plan import Limits
        binary = sys.stdin.buffer.read(MAX_BYTES+1)
        archive = build(binary, args.name, args.release, export=args.export, args=tuple(args.arg),
                        limits=Limits(fuel=args.fuel))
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
    check(not args.allow_display or args.allow_boot, "--allow-display requires --allow-boot")
    check(not args.allow_keyboard or args.allow_display, "--allow-keyboard requires --allow-display")
    check(not args.allow_broker or args.allow_boot, "--allow-broker requires --allow-boot")
    if args.allow_broker:
        policy |= mask(["NetBroker", "Dma"])
    if args.allow_boot:
        policy |= astral_machine.Plan(args.arch, 1, astral_machine.GRANTS.index(args.allow_boot),
                                      args.allow_display, keyboard=args.allow_keyboard).mask
    publishers = []
    for source in args.publisher:
        with Path(source).open("rb") as stream:
            public = stream.read(BUNDLE+1)
        publishers.append(Publisher(public, policy))
    initialize(args.store, publishers, policy=policy, arch=args.arch)
    print(json.dumps(dict(arch=args.arch, ceiling=caps(policy), publishers=len(publishers))))


def firmware_check(args):
    from astral_firmware import Bundle, Window
    with Store(args.store) as store:
        bundle = Bundle(store, args.root, args.target)
        report = dict(root=args.root, firmware=bundle.root, target=args.target)
        if args.target == "ad102":
            check(args.window and not args.source)
            window = Window(*(int(n, 0) for n in args.window))
            if args.radix3:
                from nv_ad102 import prepare
                boot = prepare(bundle, window)
                report["radix3"] = boot.summary()
                parts = boot.parts
            else:
                parts = bundle.stage(window)
            records = [dict(role=p.role, iova=p.iova, size=p.size, pages=len(p.pages)//4096)
                       for p in parts]
        else:
            check(args.source and not args.window and not args.radix3)
            with subdirectory(args.source) as source:
                records = bundle.attest(source)
        print(json.dumps(dict(report, parts=records)))


def main(argv):
    parser = argparse.ArgumentParser(prog="astral", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", allow_abbrev=False, help="create a new owner-only generation store")
    init.add_argument("store")
    init.add_argument("--publisher", action="append", required=True, metavar="PUBLIC")
    init.add_argument("--allow", action="append", default=[], metavar="CAPABILITY")
    init.add_argument("--arch", choices=sorted(ISA), default="rv64")
    init.add_argument("--allow-boot", choices=astral_machine.GRANTS,
                      help="authorize the serial machine and its maximum volume access")
    init.add_argument("--allow-display", action="store_true",
                      help="allow an explicit display grant for boot profiles")
    init.add_argument("--allow-keyboard", action="store_true",
                      help="allow an explicit keyboard grant for graphical boot profiles")
    init.add_argument("--allow-broker", action="store_true",
                      help="allow the initial task a single-origin network broker at boot")
    machine = commands.add_parser("machine", help="sign a machine from a source build or image directory",
                                  allow_abbrev=False)
    source = machine.add_mutually_exclusive_group(required=True)
    source.add_argument("--images", help="offline image directory for one architecture")
    source.add_argument("--from-source", action="store_true", help="build using this checkout")
    net = machine.add_mutually_exclusive_group()
    net.add_argument("--net-origin", action="append", help="sign one public HTTPS origin")
    net.add_argument("--local-origin", action="append", help="sign one literal loopback HTTP(S) origin")
    machine.add_argument("--arch", choices=sorted(ISA), default="rv64")
    machine.add_argument("--harts", type=int, choices=range(1, 5), default=1)
    machine.add_argument("--access", choices=astral_machine.GRANTS, default="diskless")
    machine.add_argument("--uefi", action="store_true", help="include the serial x86_64 UEFI loader from source")
    machine.add_argument("--display", action="store_true", help="require the guest display at boot")
    machine.add_argument("--keyboard", action="store_true", help="require QEMU window input with --display")
    machine.add_argument("--service", type=Path, metavar="FILE",
                         help="bind a Vesh frame reduction to the worker with --from-source")
    build = commands.add_parser("pack", help="sign a Castore stream or an explicit directory")
    build.add_argument("--source", help="read an explicit host directory instead of Castore stdin")
    policy = commands.add_parser("policy", help="build and sign a fixed Vesper policy model")
    policy.add_argument("--slot", choices=sorted(SLOTS), required=True)
    policy.add_argument("--preference", choices=("baseline", "ranked"), required=True)
    policy.add_argument("--arch", choices=sorted(ISA), default="rv64")
    guest = commands.add_parser("wasm", help="sign a closed integer core module from standard input")
    guest.add_argument("--name", required=True)
    guest.add_argument("--release", default="0.1.0")
    guest.add_argument("--export", default="main")
    guest.add_argument("--arg", action="append", default=[], type=int)
    guest.add_argument("--fuel", type=int, default=1 << 20)
    oci = commands.add_parser("oci-import", allow_abbrev=False,
                              help="sign a local OCI image layout as an inert Linux sysroot")
    oci.add_argument("layout", type=Path)
    oci.add_argument("--ref", help="OCI reference name or complete manifest digest")
    oci.add_argument("--arch", choices=sorted(ISA), required=True)
    oci.add_argument("--name", required=True, help="Astral package name, such as @demo/linux")
    oci.add_argument("--release", default="0.1.0")
    firmware = commands.add_parser("firmware", allow_abbrev=False,
                                   help="sign firmware or measured Apple carveout descriptors as data")
    firmware.add_argument("--target", required=True, choices=("ad102", "t8132"))
    firmware.add_argument("--source", required=True, type=Path)
    firmware.add_argument("--release", default="0.1.0")
    inspect = commands.add_parser("firmware-check", allow_abbrev=False,
                                  help="check an exact signed package against a hosted driver grant")
    inspect.add_argument("--target", required=True, choices=("ad102", "t8132"))
    inspect.add_argument("--store", type=Path, required=True)
    inspect.add_argument("--root", required=True, help="full package root from an independent pin")
    inspect.add_argument("--radix3", action="store_true",
                         help="include GSP firmware page tables in the AD102 test aperture")
    grant = inspect.add_mutually_exclusive_group(required=True)
    grant.add_argument("--source", type=Path, help="independent Apple boot snapshot directory")
    grant.add_argument("--window", nargs=5, metavar=("DOMAIN", "PASID", "EPOCH", "BASE", "SIZE"),
                       help="hosted AD102 test aperture, decimal or 0x-prefixed")
    run = commands.add_parser("run", help="recheck and run the active Wasm package")
    run.add_argument("store")
    switch = commands.add_parser("switch", allow_abbrev=False,
                                 help="trial a signed generation in QEMU before committing the system profile")
    switch.add_argument("generation", help="generation number or full root")
    switch.add_argument("--store", type=Path, required=True, help="owner's Astral store")
    switch.add_argument("--uefi", action="store_true", required=True, help="boot a one-shot OVMF trial")
    switch.add_argument("--volume", type=Path, help="existing Oxbow data volume for both boot options")
    switch.add_argument("--write-volume", action="store_true", help="grant the VM writes to that volume")
    for child in (build, policy, guest, machine, oci, firmware):
        child.add_argument("--vault", required=True)
        child.add_argument("--key", required=True)
        child.add_argument("--stamp", type=int, default=0, help="unsigned provenance timestamp")
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            provision(args)
        elif args.command == "firmware-check":
            firmware_check(args)
        elif args.command == "switch":
            from efi_slots import Fallback, Trial
            trial = Trial(args.volume, args.write_volume)
            with Store(args.store) as store:
                try:
                    print(json.dumps(store.activate(args.generation, uefi=trial)))
                except Fallback as err:
                    print(f"astral: {err}", file=sys.stderr)
                    return 3
        elif args.command == "run":
            from astral_wasm import launch
            with Store(args.store) as store:
                result = launch(store)
                print(json.dumps(dict(status=result.status, arch=result.arch, value=result.value,
                                      remaining=result.remaining, module=result.module,
                                      binding=result.receipt.binding)))
                if result.status != "ok":
                    return 3
        else:
            pack(args)
        return 0
    except (ValueError, OSError, CliDiag, subprocess.SubprocessError):
        print("astral: invalid grant, package, publisher or store", file=sys.stderr)
        return 2

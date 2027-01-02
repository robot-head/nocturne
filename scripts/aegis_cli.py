"""Read signed image metadata, fault in file ranges or boot a disposable Linux VM."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import subprocess
import sys

from aegis_image import Image
from aegis_vm import MAX_IO, run
from astral_store import Store
from chronicle import Diverged
from conduit import Legacy
from gpu_grant import DEVICES
from wayland_bridge import frame_limit


def output(stream, raw):
    stream.buffer.write(Legacy().feed(raw) if stream.isatty() else raw)


def main(argv):
    parser = argparse.ArgumentParser(prog="aegis", allow_abbrev=False,
                                     epilog="Use run ... -- ARG ... to replace OCI Cmd.")
    actions = parser.add_subparsers(dest="action", required=True)
    for name in ("inspect", "read", "run"):
        sub = actions.add_parser(name, allow_abbrev=False)
        sub.add_argument("--store", type=Path, required=True)
        sub.add_argument("generation", help="generation number or full signed package root")
        if name == "read":
            sub.add_argument("file", help="path relative to the Linux root")
            sub.add_argument("--offset", type=int, default=0)
            sub.add_argument("--size", type=int, default=4096)
        if name == "run":
            sub.add_argument("--kernel", type=Path, help="trusted Linux boot image for Tier 2 only")
            sub.add_argument("--gpu-model", choices=DEVICES,
                             help="grant a Tier 2 compute channel on the scripted board")
            sub.add_argument("--gpu-firmware", metavar="ROOT", help="signed firmware package root")
            sub.add_argument("--gpu-handoff", type=Path, metavar="DIR",
                             help="measured Apple firmware directory for AGX")
            sub.add_argument("--wayland-png", type=Path, metavar="FILE",
                             help="grant one Tier 2 Wayland surface and save its first frame")
            sub.add_argument("--wayland-frame", type=int, metavar="N",
                             help="use VirtIO to capture frame N in direct QEMU (1 to 240)")
            sub.add_argument("--stage2", action="store_true",
                             help="start Linux under Nocturne in QEMU (Arm EL2, RV64-H) or Bochs (x86 VMX)")
            sub.add_argument("--arm16", action="store_true", help="Tier 1 on the 16 KiB Arm board")
            mode = sub.add_mutually_exclusive_group()
            mode.add_argument("--record", type=Path, help="save a private Tier 1 Chronicle")
            mode.add_argument("--replay", type=Path, help="check a Tier 1 re-execution against a Chronicle")
            sub.add_argument("--root", help="independent BLAKE3 root for --replay")
            sub.add_argument("--file", action="append", default=[], metavar="GUEST_PATH",
                             help="grant a Tier 1 process read access to one absolute image path")
            sub.add_argument("--entrypoint", help="override OCI executable")
            sub.add_argument("--stdin", action="store_true", help="pass up to 1 MiB from stdin")
            sub.add_argument("--timeout", type=float,
                             help="emulator seconds (45, 120 for compute, 300 for Bochs or Wayland)")
            sub.add_argument("--max-memory", type=int, default=512, help="admission limit in MiB")
            sub.add_argument("--max-fuel", type=int, default=4 << 20)
    split = argv.index("--") if "--" in argv else len(argv)
    args = parser.parse_args(argv[:split])
    if args.action != "run" and split != len(argv):
        parser.error("only run takes a command")
    try:
        with Store(args.store) as store:
            if args.action == "run":
                if (args.replay is None) != (args.root is None):
                    parser.error("use --replay and --root together")
                if args.kernel and (args.arm16 or args.file or args.record or args.replay):
                    parser.error("--arm16, --file, --record and --replay require Tier 1")
                if args.stage2 and not args.kernel:
                    parser.error("--stage2 requires --kernel and a Tier 2 image")
                if args.wayland_png and not args.kernel:
                    parser.error("--wayland-png requires --kernel and a Tier 2 image")
                if args.gpu_model and (not args.kernel or args.stage2):
                    parser.error("--gpu-model requires --kernel and direct QEMU")
                if bool(args.gpu_model) != bool(args.gpu_firmware):
                    parser.error("use --gpu-model and --gpu-firmware together")
                if (args.gpu_model == "agx") != bool(args.gpu_handoff):
                    parser.error("--gpu-handoff is required only with --gpu-model agx")
                more = frame_limit(args.wayland_frame, wayland=args.wayland_png, stage2=args.stage2)
                image = Image(store, args.generation, memory=args.max_memory, fuel=args.max_fuel,
                              tiers=2 if args.kernel else 1, gpu=DEVICES.get(args.gpu_model, 0))
                data = sys.stdin.buffer.read(MAX_IO+1) if args.stdin else b""
                if args.kernel:
                    channel = nullcontext()
                    if args.gpu_model:
                        from aegis_gpu import connect
                        channel = connect(image, args.gpu_firmware, args.gpu_handoff)
                    with channel as gpu:
                        result = run(image, args.kernel, argv[split+1:], entry=args.entrypoint,
                                     stdin=data, timeout=args.timeout, stage2=args.stage2, gpu=gpu,
                                     wayland=args.wayland_png is not None, on_frame=more)
                    if result.surface is not None:
                        from wayland_bridge import write_png
                        write_png(args.wayland_png, result.surface)
                else:
                    from aegis_elf import run as native
                    trace = None
                    if args.record or args.replay:
                        from aegis_chronicle import Session
                        trace = Session.load(args.replay, args.root) if args.replay else Session()
                    result = native(image, argv[split+1:], entry=args.entrypoint, arm16=args.arm16,
                                    stdin=data, timeout=45 if args.timeout is None else args.timeout,
                                    files=args.file, trace=trace)
                    if trace:
                        if args.record:
                            trace.write(args.record)
                        print(f"Chronicle root={trace.root.hex()} calls={trace.count}", file=sys.stderr)
                output(sys.stdout, result.stdout)
                output(sys.stderr, result.stderr)
                return result.status
            image = Image(store, args.generation, memory=4096, fuel=1 << 24, gpu=None)
            if args.action == "inspect":
                print(json.dumps(image.summary(), sort_keys=True))
            else:
                output(sys.stdout, image.read(args.file, args.offset, args.size))
        return 0
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        msg = str(exc) if type(exc) in (ValueError, TimeoutError, Diverged) else "cannot open image or run guest"
        print("aegis:", ascii(msg), file=sys.stderr)
        return 125

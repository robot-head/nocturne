"""A Linux devbox lock grants no paths. The operator supplies all host resources."""
import argparse
import os
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys

from blake3 import blake3

from aegis_cli import output
from aegis_image import Image
from aegis_oci import local
from aegis_vm import MAX_IO, run
from astral_cli import subdirectory
from astral_manifest import check, fields, root_bytes
from astral_store import Store
from crucible import document, metadata
from linux_project import Project, engine
from oxbow import Volume
from wayland_bridge import frame_limit

DESCRIPTORS = ("Loom.toml", "flake.lock", "devcontainer.json")
PINS = ("sysroot", "toolchain", "kernel", "project")
LOCK = "Crucible-linux.lock"


def descriptor(fd, requested):
    if requested is None:
        files = set(DESCRIPTORS).intersection(os.listdir(fd))
        check(len(files) == 1, "select one project descriptor with --manifest")
        requested = files.pop()
    check(requested in DESCRIPTORS)
    raw = metadata(fd, requested)
    check(raw, "empty project descriptor")
    return requested, blake3(raw).digest()


def identity(image, kernel, project):
    return image.root, image.pkg.manifest.root, blake3(kernel).digest(), project


def lock(store, path, kernel, target, manifest=None, *, wayland=False):
    image = Image(store, target, tiers=2)
    with subdirectory(path) as fd:
        name, project = descriptor(fd, manifest)
    pins = identity(image, local(None, kernel, 128 << 20), project)
    lines = ["format = 1", "", "[linux]", f'arch = "{image.arch}"', f'manifest = "{name}"',
             "emulate_4k_granule = false", f"enable_wayland_gui = {str(wayland).lower()}",
             "allow_gpu_compute = false"]
    lines.extend(f'{key} = "{value.hex()}"' for key, value in zip(PINS, pins, strict=True))
    return ("\n".join(lines)+"\n").encode()


@dataclass(frozen=True)
class Devbox:
    image: Image
    kernel: bytes
    stage2: bool = False
    wayland: bool = False

    @classmethod
    def open(cls, store, path, kernel, *, stage2=False, wayland=False):
        with subdirectory(path) as fd:
            doc = document(metadata(fd, LOCK))
            fields(doc, ("format", "linux"))
            check(type(doc["format"]) is int and doc["format"] == 1)
            item = doc["linux"]
            flags = ("emulate_4k_granule", "enable_wayland_gui", "allow_gpu_compute")
            fields(item, ("arch", "manifest", *flags, *PINS))
            check(item["arch"] == store.arch and all(type(item[k]) is bool for k in flags))
            check(type(item["manifest"]) is str)
            _, project = descriptor(fd, item["manifest"])
        policy = sum(int(item[name]) << i for i, name in enumerate(flags))
        if wayland:
            policy |= 8
        pins = b"".join(root_bytes(item[key]) for key in PINS)
        image = Image(store, item["toolchain"], tiers=2)
        # Boot precisely the kernel whose bytes were checked, even across a rename.
        boot = local(None, kernel, 128 << 20)
        actual = b"".join(identity(image, boot, project))
        check(engine().call("admit", pins, actual, policy),
              "display grant and enable_wayland_gui must agree"
              if item["enable_wayland_gui"] != wayland else "stale or unsupported Linux devbox lock")
        return cls(image, boot, stage2, wayland)

    def execute(self, argv, *, stdin=b"", timeout=None, project=None, commit=False,
                checkpoint=lambda: None, present=None, on_frame=None, seat=None):
        check(argv and argv[0], "supply a guest command after --")
        check(not commit or project is not None)
        check(present is None or self.wayland, "Wayland output requires a display grant")
        result = run(self.image, self.kernel, argv[1:], entry=argv[0], stdin=stdin,
                     timeout=timeout, project=project, checkpoint=checkpoint,
                     stage2=self.stage2, wayland=self.wayland, on_frame=on_frame, seat=seat)
        checkpoint()
        if result.status == 0 and present is not None:
            present(result.surface)
            checkpoint()
        if project is not None:
            project.finish(result, commit=commit)
        return result


def main(argv):
    parser = argparse.ArgumentParser(prog="crucible", allow_abbrev=False)
    parser.add_argument("action", choices=("lock", "dev", "exec"))
    parser.add_argument("workspace", nargs="?", type=Path, default=Path("."))
    parser.add_argument("--linux", action="store_true", required=argv[0] != "exec")
    parser.add_argument("--store", required=True, type=Path)
    parser.add_argument("--kernel", required=True, type=Path)
    if argv[0] == "lock":
        parser.add_argument("--image", required=True, help="signed Tier 2 generation or package root")
        parser.add_argument("--manifest", choices=DESCRIPTORS)
        parser.add_argument("--wayland", action="store_true",
                            help="require a Wayland surface for each invocation")
    else:
        parser.add_argument("--volume", type=Path, help="Oxbow image holding project files")
        parser.add_argument("--cwd", help="non-root directory in that volume")
        parser.add_argument("--commit", action="store_true", help="publish changed files on success")
        parser.add_argument("--delete", action="store_true", help="also allow deletion on commit")
        parser.add_argument("--stdin", action="store_true")
        parser.add_argument("--stage2", action="store_true", help="boot Linux under Nocturne")
        parser.add_argument("--wayland-png", type=Path, metavar="FILE",
                            help="grant the display requested by a --wayland lock and capture one frame")
        parser.add_argument("--wayland-frame", type=int, metavar="N",
                            help="use VirtIO to capture frame N in direct QEMU (1 to 240)")
        parser.add_argument("--timeout", type=float, help="emulator seconds (45, or 300 for Bochs or Wayland)")
    end = argv.index("--") if "--" in argv else len(argv)
    args = parser.parse_intermixed_args(argv[:end])
    try:
        with ExitStack() as stack:
            store = stack.enter_context(Store(args.store))
            if args.action == "lock":
                check(end == len(argv))
                sys.stdout.buffer.write(lock(store, args.workspace, args.kernel, args.image,
                                             args.manifest, wayland=args.wayland))
                return 0
            check(bool(args.volume) == bool(args.cwd) and (not args.commit or args.volume)
                  and (not args.delete or args.commit), "inconsistent project directory grant")
            more = frame_limit(args.wayland_frame, wayland=args.wayland_png, stage2=args.stage2)
            devbox = Devbox.open(store, args.workspace, args.kernel, stage2=args.stage2,
                                 wayland=args.wayland_png is not None)
            project = None
            if args.volume:
                volume = stack.enter_context(Volume(args.volume))
                project = stack.enter_context(Project.open(volume, args.cwd, commit=args.commit,
                                                           delete=args.delete))
            data = sys.stdin.buffer.read(MAX_IO+1) if args.stdin else b""
            show = None
            if args.wayland_png:
                from functools import partial
                from wayland_bridge import write_png
                show = partial(write_png, args.wayland_png)
            result = devbox.execute(argv[end+1:], stdin=data, timeout=args.timeout,
                                    project=project, commit=args.commit, present=show, on_frame=more)
            output(sys.stdout, result.stdout)
            output(sys.stderr, result.stderr)
            return result.status
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as err:
        msg = str(err) if type(err) in (ValueError, TimeoutError) else "cannot open devbox or run guest"
        print("crucible:", ascii(msg), file=sys.stderr)
        return 125

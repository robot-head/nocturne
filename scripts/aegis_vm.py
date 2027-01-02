"""Boot one signed OCI process in a diskless Linux guest under QEMU TCG."""
from contextlib import ExitStack
from dataclasses import dataclass, replace
import os
from pathlib import Path
import selectors
import socket
import stat
import struct
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic

from aegis_oci import local
from astral_manifest import check
from rv64 import ROOT, zig
from wayland_bridge import HEADER, MAX_FRAME, Surface, import_frame

TARGET = {
    "x86_64": ("x86_64", "q35", "max", "ttyS0"),
    "aarch64": ("aarch64", "virt", "max", "ttyAMA0"),
    "rv64": ("riscv64", "virt", "rv64", "ttyS0"),
}
START = b"\nNOC-AEGIS-1\0"
PROJECT = b"\nNOC-PROJECT-1\n"
WAYLAND = b"\nNOC-WAYLAND-1\n"
END = b"\nNOC-END-1\n"
MAX_IO = 1 << 20
MAX_SERIAL = 4*MAX_IO + 65536
DIR = stat.S_IFDIR | 0o755
FILE = stat.S_IFREG | 0o400
DEV = stat.S_IFCHR | 0o666


class Newc:
    """Emit a deterministic Linux initramfs without extracting guest paths."""

    def __init__(self):
        self.data = bytearray()
        self.seen = set()

    def add(self, name, mode=DIR, data=b"", *, uid=0, gid=0, major=0, minor=0):
        check(name not in self.seen and 0 < len(name) < 4096 and b"\0" not in name)
        self.seen.add(name)
        header = (len(self.seen), mode, uid, gid, 1, 0, len(data), 0, 0, major, minor, len(name)+1, 0)
        self.data.extend(b"070701"+b"".join(b"%08x" % n for n in header)+name+b"\0")
        self.data.extend(bytes(-len(self.data) % 4))
        self.data.extend(data)
        self.data.extend(bytes(-len(self.data) % 4))

    def finish(self):
        self.add(b"TRAILER!!!", 0)
        self.data.extend(bytes(-len(self.data) % 512))
        return self.data


def initrd(image, init, control, stdin, *, project=None, checkpoint=lambda: None, wayland=False,
           interactive=False):
    check(wayland or not interactive, "input requires Wayland")
    check(image.tier == 2 and len(stdin) <= MAX_IO)
    image.pkg.manifest.verify_files(image.pkg.tree, checkpoint)
    fs = Newc()
    fs.add(b"init", stat.S_IFREG | 0o500, init)
    fs.add(b"dev")
    fs.add(b"dev/console", stat.S_IFCHR | 0o600, major=5, minor=1)
    fs.add(b"devices")
    for name, minor in ((b"null", 3), (b"zero", 5), (b"random", 8), (b"urandom", 9)):
        fs.add(b"devices/"+name, DEV, major=1, minor=minor)
    fs.add(b"input", FILE, stdin)
    fs.add(b"control", FILE, control)
    if image.gpu:
        fs.add(b"gpu", FILE)
    if wayland:
        fs.add(b"bridge", stat.S_IFDIR | 0o555)
        fs.add(b"devices/shm")
    if interactive:
        from wayland_seat import keymap
        fs.add(b"bridge/keymap", stat.S_IFREG | 0o444, keymap())
    fs.add(b"rootfs")
    for key in (b"dev", b"tmp"):
        if key not in image.entries:
            fs.add(b"rootfs/"+key)
        else:
            check(stat.S_ISDIR(image.entries[key].mode), "invalid Linux mount point")
    for key, item in image.entries.items():
        checkpoint()
        content = b"" if stat.S_ISDIR(item.mode) else image.file(key, checkpoint)
        fs.add(b"rootfs/"+key, item.mode, content, uid=item.uid, gid=item.gid)
    if project is not None:
        workspace = image.entries.get(b"workspace")
        if workspace is None:
            fs.add(b"rootfs/workspace")
        else:
            check(stat.S_ISDIR(workspace.mode), "invalid workspace mount point")
        uid, gid = image.identity()
        project.pack(fs, uid, gid)
    return fs.finish()


@dataclass(frozen=True)
class Result:
    status: int
    stdout: bytes
    stderr: bytes
    project: bytes | None = None
    surface: Surface | None = None


def parse(serial, *, wayland=False):
    _, sep, data = serial.partition(START)
    check(sep and len(data) >= 12, "no Aegis result from Linux PID 1")
    status, out, err = struct.unpack_from("<3I", data)
    check(status < 65536 and (os.WIFEXITED(status) or os.WIFSIGNALED(status)))
    check(max(out, err) <= MAX_IO)
    tail = data[12+out+err:]
    project = None
    if tail.startswith(PROJECT):
        tail = tail[len(PROJECT):]
        check(len(tail) >= 4 and status == 0, "unexpected workspace result")
        size, = struct.unpack_from("<I", tail)
        check(size <= 2*MAX_IO)
        project = bytes(tail[4:4+size])
        tail = tail[4+size:]
    surface = None
    if wayland and status == 0:
        check(tail.startswith(WAYLAND), "missing Wayland surface")
        tail = tail[len(WAYLAND):]
        check(len(tail) >= 4, "short Wayland record")
        size, = struct.unpack_from("<I", tail)
        check(HEADER.size < size <= MAX_FRAME+HEADER.size and len(tail) >= 4+size,
              "invalid Wayland record size")
        # One connection and one presentation per disposable guest.
        surface = import_frame(bytes(tail[4:4+size]), 1)
        tail = tail[4+size:]
    check(tail.startswith(END), "incomplete Aegis result")
    code = os.waitstatus_to_exitcode(status)
    return Result(code if code >= 0 else 128-code, bytes(data[12:12+out]),
                  bytes(data[12+out:12+out+err]), project, surface)


def build_init(arch, directory, checkpoint, *, wayland=False, streaming=False, interactive=False):
    check(wayland or not streaming, "display port requires Wayland")
    check(streaming or not interactive, "input requires a live display port")
    path = directory/"init"
    files = [ROOT/"aegis/data/init.zig"]
    if wayland:
        from capsule import TARGETS
        from native import compile_object
        from wayland_bridge import EXPORTS
        target = TARGETS[TARGET[arch][0]][1]+"-unknown-linux-gnu"
        obj = compile_object(ROOT/"aegis/wayland", directory, "wayland", EXPORTS,
                             triple=target, quiet=True)
        checkpoint()
        main = "seat.zig" if interactive else "stream.zig" if streaming else "gui.zig"
        files = [ROOT/"aegis/data"/main, obj]
    cmd = [*zig(), "build-exe", *files, "-target",
           TARGET[arch][0]+"-linux-musl", "-O", "ReleaseSmall", "-fstrip",
           "-femit-bin="+str(path)]
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL) as proc:
        try:
            while proc.poll() is None:
                checkpoint()
                try:
                    proc.wait(timeout=0.05)
                except subprocess.TimeoutExpired:
                    pass
            if proc.returncode:
                raise subprocess.CalledProcessError(proc.returncode, cmd)
        finally:
            if proc.poll() is None:
                proc.kill()
    return path.read_bytes()


def command(arch, memory, kernel, ramdisk):
    isa, machine, cpu, tty = TARGET[arch]
    qemu = os.environ.get("QEMU_"+arch.upper(), "qemu-system-"+isa)
    return [qemu, "-nodefaults", "-no-user-config", "-machine", machine,
            "-accel", "tcg", "-cpu", cpu, "-m", str(memory), "-smp", "1",
            "-nic", "none", "-display", "none", "-monitor", "none", "-serial", "stdio",
            "-no-reboot", "-kernel", kernel, "-initrd", ramdisk,
            "-append", f"console={tty} quiet loglevel=0 panic=-1 rdinit=/init"]


def port_options(display, gpu):
    ports = []
    fds = []
    args = []
    for nr, (name, port) in enumerate((("display", display), ("gpu", gpu)), 1):
        if port is None:
            continue
        if not ports:
            args += ["-device", "virtio-serial-pci,id=bridge,disable-legacy=on"]
        _, peer, _ = port
        fds.append(peer.fileno())
        ports.append(port)
        args += ["-chardev", f"socket,id={name},fd={peer.fileno()}",
                 "-device", f"virtserialport,bus=bridge.0,nr={nr},chardev={name},name=org.nocturne.{name}"]
    return args, tuple(fds), ports


def capture(cmd, timeout, checkpoint=lambda: None, *, stage2=False, wayland=False, display=None, gpu=None):
    check(0 < timeout <= 300)
    options, fds, ports = port_options(display, gpu)
    check(not (ports and stage2) and not (display and wayland), "conflicting VirtIO transport")
    cmd = [*cmd, *options]
    serial = bytearray()
    deadline = monotonic()+timeout
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          pass_fds=fds, start_new_session=True) as proc, selectors.DefaultSelector() as poll:
        try:
            for host, peer, stream in ports:
                peer.close()
                poll.register(host, selectors.EVENT_READ, stream)
            poll.register(proc.stdout, selectors.EVENT_READ)
            while poll.get_map():
                checkpoint()
                remaining = deadline-monotonic()
                if remaining <= 0:
                    raise TimeoutError("Linux guest timed out")
                interval = 0.05
                if display is not None and display[2].seat is not None:
                    block = display[2].controls()
                    if block:
                        display[0].sendall(block)
                    interval = 0.01
                for key, _ in poll.select(min(interval, remaining)):
                    block = os.read(key.fd, 65536)
                    if not block:
                        poll.unregister(key.fd)
                    elif key.fileobj is proc.stdout:
                        serial.extend(block)
                        check(len(serial) <= MAX_SERIAL+(MAX_FRAME if wayland else 0),
                              "Linux serial limit exceeded")
                    else:
                        ack = key.data.feed(block)
                        if ack is not None:
                            key.fileobj.sendall(ack)
            while proc.poll() is None:
                checkpoint()
                if monotonic() >= deadline:
                    raise TimeoutError("QEMU did not shut down")
                try:
                    proc.wait(timeout=0.05)
                except subprocess.TimeoutExpired:
                    pass
            check(proc.returncode == 0, "QEMU failed")
        finally:
            if proc.poll() is None:
                proc.kill()
    if stage2:
        from guest_boot import RETIRED
        check(serial.endswith(RETIRED), "stage-2 guest did not retire cleanly")
    result = parse(serial, wayland=wayland)
    if gpu is not None:
        gpu[2].finish(result.status)
    if display is not None:
        return replace(result, surface=display[2].finish(result.status))
    return result


def run(image, kernel, args=(), *, stdin=b"", entry=None, timeout=None, project=None,
        checkpoint=lambda: None, stage2=False, wayland=False, on_frame=None, seat=None, gpu=None):
    check(image.tier == 2, "expected a Tier 2 image")
    check(on_frame is None or (wayland and not stage2), "live display requires direct QEMU and Wayland")
    check(seat is None or on_frame is not None, "seat requires a live display")
    check((gpu is None and image.gpu == 0) or
          (gpu is not None and not stage2 and gpu.grant.device == image.gpu
           and gpu.grant.identity == image.pkg.manifest.root and not gpu.closed),
          "missing or mismatched GPU channel")
    if timeout is None:
        timeout = 300 if wayland or (stage2 and image.arch == "x86_64") else 45
        if gpu is not None:
            timeout = max(timeout, 120)
    check(0 < timeout <= 300, "invalid guest timeout")
    control = image.control(args, entry=entry, cwd="/workspace" if project is not None else None,
                            wayland=wayland)
    with TemporaryDirectory(prefix="aegis-") as tmp:
        work = Path(tmp)
        checkpoint()
        init = build_init(image.arch, work, checkpoint, wayland=wayland,
                          streaming=on_frame is not None, interactive=seat is not None)
        boot = kernel if isinstance(kernel, bytes) else local(None, kernel, 128 << 20)
        (work/"kernel").write_bytes(boot)
        disk = initrd(image, init, control, stdin, project=project, checkpoint=checkpoint,
                      wayland=wayland, interactive=seat is not None)
        check(2*len(disk) <= image.memory << 20, "initramfs exceeds memory budget")
        (work/"initrd").write_bytes(disk)
        checkpoint()
        if stage2 and image.arch == "x86_64":
            import guest_vmx
            serial = guest_vmx.run(work, image.memory, boot, disk, timeout, checkpoint,
                                   serial_limit=MAX_SERIAL+(MAX_FRAME if wayland else 0))
            result = parse(serial, wayland=wayland)
        elif stage2:
            import guest_boot
            cmd = guest_boot.command(image.arch, image.memory, boot, work, wayland=wayland)
            checkpoint()
            result = capture(cmd, timeout, checkpoint, stage2=True, wayland=wayland)
        else:
            cmd = command(image.arch, image.memory, work/"kernel", work/"initrd")
            with ExitStack() as sockets:
                from wayland_bridge import Stream

                def connect(stream):
                    if stream is None:
                        return None
                    host, peer = socket.socketpair()
                    sockets.enter_context(host)
                    sockets.enter_context(peer)
                    host.settimeout(2)
                    return host, peer, stream

                live = Stream(on_frame, seat) if on_frame is not None else None
                result = capture(cmd, timeout, checkpoint, wayland=wayland and live is None,
                                 display=connect(live), gpu=connect(gpu))
        check((result.project is not None) == (project is not None and result.status == 0),
              "missing or unsolicited workspace")
        return result

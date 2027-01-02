"""Boot one signed OCI process in a diskless Linux guest under QEMU TCG."""
from dataclasses import dataclass
import os
from pathlib import Path
import selectors
import stat
import struct
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic

from aegis_oci import local
from astral_manifest import check
from rv64 import ROOT, zig

TARGET = {
    "x86_64": ("x86_64", "q35", "max", "ttyS0"),
    "aarch64": ("aarch64", "virt", "max", "ttyAMA0"),
    "rv64": ("riscv64", "virt", "rv64", "ttyS0"),
}
START = b"\nNOC-AEGIS-1\0"
PROJECT = b"\nNOC-PROJECT-1\n"
END = b"\nNOC-END-1\n"
MAX_IO = 1 << 20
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


def initrd(image, init, control, stdin, *, project=None, checkpoint=lambda: None):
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


def parse(serial):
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
    check(tail.startswith(END), "incomplete Aegis result")
    code = os.waitstatus_to_exitcode(status)
    return Result(code if code >= 0 else 128-code, bytes(data[12:12+out]),
                  bytes(data[12+out:12+out+err]), project)


def build_init(arch, directory, checkpoint):
    path = directory/"init"
    cmd = [*zig(), "build-exe", ROOT/"aegis/data/init.zig", "-target",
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


def capture(cmd, timeout, checkpoint=lambda: None, *, stage2=False):
    check(0 < timeout <= 300)
    serial = bytearray()
    deadline = monotonic()+timeout
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          start_new_session=True) as proc, selectors.DefaultSelector() as poll:
        try:
            poll.register(proc.stdout, selectors.EVENT_READ)
            while True:
                checkpoint()
                remaining = deadline-monotonic()
                if remaining <= 0:
                    raise TimeoutError("Linux guest timed out")
                if not poll.select(min(0.05, remaining)):
                    continue
                block = os.read(proc.stdout.fileno(), 65536)
                if not block:
                    break
                serial.extend(block)
                check(len(serial) <= 4*MAX_IO, "Linux serial limit exceeded")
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
    return parse(serial)


def run(image, kernel, args=(), *, stdin=b"", entry=None, timeout=None, project=None,
        checkpoint=lambda: None, stage2=False):
    check(image.tier == 2, "expected a Tier 2 image")
    if timeout is None:
        timeout = 300 if stage2 and image.arch == "x86_64" else 45
    check(0 < timeout <= 300, "invalid guest timeout")
    control = image.control(args, entry=entry, cwd="/workspace" if project is not None else None)
    with TemporaryDirectory(prefix="aegis-") as tmp:
        work = Path(tmp)
        checkpoint()
        init = build_init(image.arch, work, checkpoint)
        boot = kernel if isinstance(kernel, bytes) else local(None, kernel, 128 << 20)
        (work/"kernel").write_bytes(boot)
        disk = initrd(image, init, control, stdin, project=project, checkpoint=checkpoint)
        check(2*len(disk) <= image.memory << 20, "initramfs exceeds memory budget")
        (work/"initrd").write_bytes(disk)
        checkpoint()
        if stage2 and image.arch == "x86_64":
            import guest_vmx
            serial = guest_vmx.run(work, image.memory, boot, disk, timeout, checkpoint)
            result = parse(serial)
        elif stage2:
            import guest_boot
            cmd = guest_boot.command(image.arch, image.memory, boot, work)
            checkpoint()
            result = capture(cmd, timeout, checkpoint, stage2=True)
        else:
            cmd = command(image.arch, image.memory, work/"kernel", work/"initrd")
            result = capture(cmd, timeout, checkpoint)
        check((result.project is not None) == (project is not None and result.status == 0),
              "missing or unsolicited workspace")
        return result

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


def initrd(image, init, control, stdin):
    check(image.tier == 2 and len(stdin) <= MAX_IO)
    image.pkg.manifest.verify_files(image.pkg.tree)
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
        content = b"" if stat.S_ISDIR(item.mode) else image.file(key)
        fs.add(b"rootfs/"+key, item.mode, content, uid=item.uid, gid=item.gid)
    return fs.finish()


@dataclass(frozen=True)
class Result:
    status: int
    stdout: bytes
    stderr: bytes


def parse(serial):
    _, sep, data = serial.partition(START)
    check(sep and len(data) >= 12, "no Aegis result from Linux PID 1")
    status, out, err = struct.unpack_from("<3I", data)
    check(status < 65536 and (os.WIFEXITED(status) or os.WIFSIGNALED(status)))
    check(max(out, err) <= MAX_IO and data[12+out+err:].startswith(END),
          "incomplete Aegis result")
    code = os.waitstatus_to_exitcode(status)
    return Result(code if code >= 0 else 128-code, bytes(data[12:12+out]), bytes(data[12+out:12+out+err]))


def build_init(arch, directory):
    path = directory/"init"
    subprocess.run([*zig(), "build-exe", ROOT/"aegis/data/init.zig", "-target",
                    TARGET[arch][0]+"-linux-musl", "-O", "ReleaseSmall", "-fstrip",
                    "-femit-bin="+str(path)], check=True)
    return path.read_bytes()


def command(arch, memory, kernel, ramdisk):
    isa, machine, cpu, tty = TARGET[arch]
    qemu = os.environ.get("QEMU_"+arch.upper(), "qemu-system-"+isa)
    return [qemu, "-nodefaults", "-no-user-config", "-machine", machine,
            "-accel", "tcg", "-cpu", cpu, "-m", str(memory), "-smp", "1",
            "-nic", "none", "-display", "none", "-monitor", "none", "-serial", "stdio",
            "-no-reboot", "-kernel", kernel, "-initrd", ramdisk,
            "-append", f"console={tty} quiet loglevel=0 panic=-1 rdinit=/init"]


def capture(cmd, timeout):
    check(0 < timeout <= 300)
    serial = bytearray()
    deadline = monotonic()+timeout
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          start_new_session=True) as proc, selectors.DefaultSelector() as poll:
        try:
            poll.register(proc.stdout, selectors.EVENT_READ)
            while True:
                if not poll.select(max(0, deadline-monotonic())):
                    raise TimeoutError("Linux guest timed out")
                block = os.read(proc.stdout.fileno(), 65536)
                if not block:
                    break
                serial.extend(block)
                check(len(serial) <= 3*MAX_IO, "Linux serial limit exceeded")
            check(proc.wait(timeout=max(0, deadline-monotonic())) == 0, "QEMU failed")
        finally:
            if proc.poll() is None:
                proc.kill()
    return parse(serial)


def run(image, kernel, args=(), *, stdin=b"", entry=None, timeout=45):
    check(image.tier == 2, "expected a Tier 2 image")
    control = image.control(args, entry=entry)
    with TemporaryDirectory(prefix="aegis-") as tmp:
        work = Path(tmp)
        init = build_init(image.arch, work)
        (work/"kernel").write_bytes(local(None, kernel, 128 << 20))
        disk = initrd(image, init, control, stdin)
        check(2*len(disk) <= image.memory << 20, "initramfs exceeds memory budget")
        (work/"initrd").write_bytes(disk)
        return capture(command(image.arch, image.memory, work/"kernel", work/"initrd"), timeout)

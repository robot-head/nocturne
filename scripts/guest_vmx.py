"""Launch the x86-64 Nocturne VMX monitor in a private Bochs 3 machine."""
from dataclasses import dataclass
import json
import os
import pty
import selectors
import shutil
import struct
import subprocess
import termios
from time import monotonic

from astral_manifest import check
from guest_boot import HV, MIB, RETIRED, compile_board
from rv64 import zig

BOARD = HV / "x86_64"
LOAD = 16 * MIB
CYLINDER = 16 * 63 * 512
CMD = (b"console=ttyS0,115200 quiet loglevel=0 acpi=off noapic nolapic pci=off "
       b"nomodeset idle=poll i8042.nokbd i8042.noaux nowatchdog panic=-1 rdinit=/init\0")


@dataclass(frozen=True)
class Image:
    params: bytes
    code: bytes
    initrd: int


def linux(memory, kernel, size):
    """Prepare Linux 64-bit boot protocol parameters in guest physical space."""
    check(64 <= memory <= 512 and memory % 32 == 0, "invalid stage-2 guest RAM")
    check(len(kernel) >= 0x270 and kernel[0x1fe:0x200] == b"\x55\xaa"
          and kernel[0x202:0x206] == b"HdrS" and kernel[0x211] & 1
          and kernel[0x236] & 1 and struct.unpack_from("<H", kernel, 0x206)[0] >= 0x20c,
          "expected a 64-bit Linux bzImage with boot protocol 2.12 or newer")
    offset = ((kernel[0x1f1] or 4) + 1) * 512
    end = 0x202 + kernel[0x201]
    align, = struct.unpack_from("<I", kernel, 0x230)
    limit, = struct.unpack_from("<I", kernel, 0x22c)
    cmdmax, = struct.unpack_from("<I", kernel, 0x238)
    preferred, span = struct.unpack_from("<QI", kernel, 0x258)
    check(end >= 0x264 and offset + 512 < len(kernel) and cmdmax >= len(CMD)
          and 4096 <= align <= LOAD and not align & (align-1)
          and (preferred == LOAD or (kernel[0x234] and preferred < LOAD)),
          "unsupported kernel load fields")
    ram = memory * MIB
    start = (min(ram, limit + 1) - size) & -4096
    code = kernel[offset:]
    check(0 < size <= ram//2 and span >= len(code) and LOAD + span <= start,
          "kernel and initrd must fit disjoint guest memory")
    params = bytearray(4096)
    params[0x1f1:end] = kernel[0x1f1:end]
    params[0x210] = 0xff
    struct.pack_into("<III", params, 0x214, LOAD, start, size)
    struct.pack_into("<I", params, 0x228, 0x91000)
    params[0x1e8] = 3
    for i, row in enumerate(((0, 0x9f000, 1), (0x9f000, 0x61000, 2), (MIB, ram-MIB, 1))):
        struct.pack_into("<QQI", params, 0x2d0 + 20*i, *row)
    return Image(bytes(params) + CMD, code, start)


def build(work, board, memory, image, disk, cpu="corei7_haswell_4770"):
    # A fresh staging disk belongs only to the monitor. The guest cannot
    # address its ports or any host files. Bochs optramimage is reserved for
    # the monitor, which fits within a single memory allocation block.
    check(cpu in ("corei7_haswell_4770", "athlon64_clawhammer"))
    params = work / "params"
    params.write_bytes(image.params)
    sectors = (len(image.code)+511)//512
    blocks = (len(disk)+511)//512
    cyl = ((sectors+blocks)*512 + CYLINDER - 1)//CYLINDER
    with (work / "payload.img").open("wb") as f:
        f.write(image.code)
        f.seek(sectors * 512)
        f.write(disk)
        f.truncate(cyl * CYLINDER)
    defines = [f"-DGUEST_MIB={memory}", f"-DRAMDISK={image.initrd:#x}",
               f"-DKERNEL_SECTORS={sectors}", f"-DDISK_SECTORS={blocks}",
               "-DPARAMS_FILE="+json.dumps(str(params))]
    for name in ("reset", "boot", "vmx"):
        subprocess.run([*zig(), "cc", "-target", "x86_64-linux-gnu", "-ffreestanding",
                        "-nostdlib", "-g0", *defines, "-c", BOARD/(name+".S"),
                        "-o", work/(name+".o")], check=True)
    ld = [*zig(), "ld.lld", "-m", "elf_x86_64", "-static", "--no-relax", "--oformat", "binary"]
    subprocess.run([*ld, "-Ttext=0xf0000", work/"reset.o", "-o", work/"reset.bin"], check=True)
    subprocess.run([*ld, "--gc-sections", "-T", HV/"kernel.ld", "--defsym=KERNEL=0x100000",
                    work/"boot.o", work/"vmx.o", board, "-o", work/"monitor.bin"], check=True)
    check((work/"reset.bin").stat().st_size == 65536, "wrong PC reset ROM size")
    (work/"bochsrc").write_text(f"""config_interface: textconfig
display_library: term
memory: guest={memory+32}, host={memory+32}, block_size=8192
cpu: model={cpu}, count=1, ips=10000000, reset_on_triple_fault=0
clock: sync=none
romimage: file=reset.bin, address=0xffff0000
vgaromimage: file=$BXSHARE/VGABIOS-lgpl-latest
optramimage1: file=monitor.bin, address=0x100000
com1: enabled=1, mode=file, dev=serial
log: vm.log
panic: action=fatal
error: action=report
info: action=ignore
debug: action=ignore
ata0-master: type=disk, path="payload.img", mode=flat, cylinders={cyl}, heads=16, spt=63
""")


def machine(work, timeout, checkpoint, *, serial_limit=4*MIB):
    # The term plugin needs a terminal even when it has no human input.
    # Drain that separate channel without sending escape codes to the user.
    bochs = shutil.which(os.environ.get("BOCHS", "bochs-bin"))
    check(bochs, "install Bochs 3 with the term plugin or set BOCHS to bochs-bin")
    master, slave = pty.openpty()
    try:
        termios.tcsetwinsize(slave, (25, 80))
        with subprocess.Popen([os.path.abspath(bochs), "-q", "-f", "bochsrc"], cwd=work,
                              env=dict(os.environ, TERM="xterm"), start_new_session=True,
                              stdin=slave, stdout=slave, stderr=slave) as proc:
            try:
                deadline = monotonic() + timeout if timeout is not None else None
                with selectors.DefaultSelector() as poll:
                    poll.register(master, selectors.EVENT_READ)
                    while proc.poll() is None:
                        checkpoint()
                        left = deadline - monotonic() if deadline is not None else 0.05
                        if left <= 0:
                            raise TimeoutError("Bochs guest timed out")
                        if poll.select(min(0.05, left)):
                            os.read(master, 65536)
                        for path in (work/"serial", work/"vm.log"):
                            if path.exists():
                                limit = serial_limit if path.name == "serial" else 4*MIB
                                check(path.stat().st_size <= limit, "Bochs output exceeds limit")
            finally:
                if proc.poll() is None:
                    proc.kill()
        # Bochs reports the emulator shutdown port as a fatal event.
        log = work / "vm.log"
        check(proc.returncode in (0, 1) and log.is_file() and log.stat().st_size <= 4*MIB
              and b"Shutdown port: shutdown requested" in log.read_bytes(),
              "Bochs did not shut down through Nocturne")
    finally:
        os.close(master)
        os.close(slave)


def emulate(work, timeout, checkpoint=lambda: None, *, serial_limit=4*MIB):
    machine(work, timeout, checkpoint, serial_limit=serial_limit)
    serial = work / "serial"
    check(serial.stat().st_size <= serial_limit, "Bochs serial limit exceeded")
    return serial.read_bytes()


def run(work, memory, kernel, disk, timeout, checkpoint, *, serial_limit=4*MIB):
    check(0 < timeout <= 300, "invalid Bochs timeout")
    image = linux(memory, kernel, len(disk))
    board = compile_board(work, "x86_64")
    checkpoint()
    build(work, board, memory, image, disk)
    checkpoint()
    trace = emulate(work, timeout, checkpoint, serial_limit=serial_limit)
    check(trace.endswith(RETIRED), "VMX guest did not retire cleanly")
    return trace

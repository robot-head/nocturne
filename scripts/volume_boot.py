"""Exercise a disposable volume through an unprivileged RV64 task."""
import shutil
import subprocess

from capsule import capsule
from guest_disk import attach
import rv64
from rv64 import ROOT, SPLASH, require


def test(work, loader, command, retired):
    raw = bytes((17*block + 31*offset) & 255 for block in range(32) for offset in range(4096))
    replacement = bytes((13*i + 9) & 255 for i in range(4096))
    for grant, write, message, completions in (
        (False, True, b"volume absent", 0),
        ("volume-ro", True, b"volume read only", 32),
        ("volume-ro", False, b"volume read only", 32),
        ("volume-rw", False, b"volume absent", 0),
        ("volume-rw", True, b"volume write flushed", 36),
    ):
        base = work/f"disk-{grant}-{write}"
        base.mkdir(exist_ok=True)
        shutil.copyfile(work/"rv64.o", base/"rv64.o")
        init, size = capsule(base, "riscv64", None, loader, [ROOT/"tests/block/volume.c"],
                             name="volume", defines=[] if completions else ["-DNO_VOLUME"])
        image, disk = base/"board.elf", base/"volume,0.raw"
        rv64.link(base, 2, init, image, disk=grant, text=size)
        disk.write_bytes(raw)
        trace = base/"device.trace"
        with attach(disk, writable=write) as (args, fds):
            output = subprocess.run([*command("riscv64", image, 2), *args, "-trace",
                                     f"enable=virtio_blk_req_complete,file={trace}"],
                                    pass_fds=fds, timeout=30, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE)
        require(output.returncode == 0 and output.stdout.startswith(SPLASH.read_bytes())
                and output.stdout.endswith(message+b"\n"+retired),
                f"volume grant {grant!r}, guest output {output.stdout[-224:]!r}")
        # With RW the last four requests are write, flush and two reads.
        count = trace.read_text().count("virtio_blk_req_complete")
        require(count == completions, f"expected {completions} device requests, got {count}")
        expected = raw
        if grant == "volume-rw" and write:
            expected = raw[:21*4096]+replacement+raw[22*4096:]
        require(disk.read_bytes() == expected, "unintended change outside volume transaction")
        print(f"riscv64 {message.decode()}, {count} completed device requests")

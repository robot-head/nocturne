"""Exercise a disposable volume through an unprivileged RV64 task."""
import shutil
import subprocess

from pathlib import Path
from tempfile import TemporaryDirectory

from capsule import TARGETS, capsule, pair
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


def link_session(work, loader, harts, grant):
    size, peer = (loader.call("capsule", TARGETS["riscv64"][0], (work/f"{n}.elf").read_bytes())
                  for n in ("user", "worker"))
    require(size and peer, "volume client or worker was not admitted")
    image = work/(grant+".elf")
    rv64.link(work, harts, pair(work), image, disk=grant, text=size, peer=peer)
    return image


def read_session(work, loader, harts, boot):
    from oxbow import Volume, format_volume
    image = link_session(work, loader, harts, "volume-ro")
    with TemporaryDirectory(dir=work) as tmp:
        disk = Path(tmp)/"oxbow,fixture.raw"
        format_volume(disk, blocks=64, volume=71)
        with Volume(disk, background=False) as fs:
            fs.mkdir("notes")
            fs.write("notes/readme", b"evening star")
            fs.write("notes/faint star", b"hello\n")
            fs.reflink("notes/readme", "copy")
            fs.write("binary", b"\x1b[2J\x00\xff\\")
            fs.write("long", b"A"*4095 + b"BC")
            fs.write("private", b"not printable", mode=2)
            fs.write("tail", b"last")
        original = disk.read_bytes()
        rows = [
            (b"oxbow info", b"Oxbow  volume=71  blocks=64  generation=9  checkpoint=1  retire=0\n"),
            (b"prism lsd", b"  dir   0 notes\n  file  12 copy\n"),
            (b"oxbow list /notes", b"  file  12 readme\n  file  6 faint star\n"),
            (b'oxbow get "notes/faint star"', b"hello\n\n"),
            (b"oxbow load /notes/readme", b"12 bytes loaded\n"),
            (b"oxbow get binary", b"\\x1b[2J\\x00\\xff\\x5c\n"),
            (b"oxbow get long", b"A"*4095 + b"BC\n"),
            (b"oxbow load binary", b"file contains non-text bytes\n"),
            (b"oxbow load long", b"file exceeds note capacity\n"),
            (b"oxbow get private", b"file unavailable\n"),
            (b"oxbow get ../copy", b"invalid path\n"),
            (b"oxbow list /notes//", b"invalid path\n"),
            (b"oxbow get other", b"not found\n"),
            (b"frame unmap", b"[console:rw | frame:unmapped | oxbow:r]\n"),
            (b"oxbow get copy", b"frame unavailable\n"),
            (b"frame map", b"[console:rw | frame:rw | oxbow:r]\n"),
            (b"frame show", b"evening star\n"),
            (b"prism vscan e", b"matches=2 0 2\n"),
        ]
        result = boot("riscv64", image, harts, b"\n".join(line for line, _ in rows), volume=disk)
        for line, response in rows:
            require(b"vesh> "+line+b"\n"+response in result, f"unexpected result for {line!r}")
        require(b"not printable" not in result and b"\x1b" not in result, "unsafe bytes on serial")
        require(original == disk.read_bytes(), "read session modified the volume")
        # Losing the last record rolls back only that file.
        disk.write_bytes(original[:9*4096]+bytes(4096)+original[10*4096:])
        result = boot("riscv64", image, harts, b"oxbow info\noxbow get tail\noxbow get copy",
                      volume=disk)
        require(b"generation=8  checkpoint=1" in result and b"get tail\nnot found\n" in result
                and b"get copy\nevening star\n" in result, "log replay did not stop at the gap")
        disk.write_bytes(bytes(8192)+original[8192:])
        result = boot("riscv64", image, harts, b"frame put saved\noxbow load copy\nframe show",
                      volume=disk)
        require(b"volume recovery failed\n" in result and b"frame show\nsaved\n" in result,
                "invalid checkpoints accepted or note lost")
        print("riscv64 Oxbow read, replay, file permissions, checked load and Prism IPC passed")

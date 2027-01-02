"""Exercise a disposable volume through an unprivileged initial task."""
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from capsule import TARGETS, capsule, pair
from guest_disk import attach
import machine_image
import ports
import rv64
from rv64 import ROOT, SPLASH, require


def test(work, loader, command, retired, *, arch="riscv64"):
    harts = 2 if arch == "riscv64" else 1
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
        init, size = capsule(base, arch, None, loader, [ROOT/"tests/block/volume.c"],
                             name="volume", defines=[] if completions else ["-DNO_VOLUME"])
        image, disk = base/"board.elf", base/"volume,0.raw"
        if arch == "riscv64":
            shutil.copyfile(work/"rv64.o", base/"rv64.o")
            rv64.link(base, harts, init, image, disk=grant, text=size)
        else:
            image = ports.link(base, arch, image, work/"board.o", False, init, size, disk=grant)
        disk.write_bytes(raw)
        trace = base/"device.trace"
        with attach(disk, arch=arch, writable=write) as (args, fds):
            output = subprocess.run([*command(arch, image, harts), *args, "-trace",
                                     f"enable=virtio_blk_req_complete,file={trace}"],
                                    pass_fds=fds, timeout=30, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE)
        require(output.returncode == (33 if arch == "x86_64" else 0)
                and output.stdout.startswith(SPLASH.read_bytes())
                and output.stdout.endswith(message+b"\n"+retired),
                f"volume grant {grant!r}, guest output {output.stdout[-224:]!r}")
        # With RW the last four requests are write, flush and two reads.
        count = trace.read_text().count("virtio_blk_req_complete")
        require(count == completions, f"expected {completions} device requests, got {count}")
        expected = raw
        if grant == "volume-rw" and write:
            expected = raw[:21*4096]+replacement+raw[22*4096:]
        require(disk.read_bytes() == expected, "unintended change outside volume transaction")
        print(f"{arch} {message.decode()}, {count} completed device requests")


def link_session(work, loader, harts, grant, *, arch="riscv64", display=False, keyboard=False):
    size, peer = (loader.call("capsule", TARGETS[arch][0], (work/f"{n}.elf").read_bytes())
                  for n in ("user", "worker"))
    require(size and peer, "volume client or worker was not admitted")
    image = work/(grant+".elf")
    if arch == "riscv64":
        rv64.link(work, harts, pair(work), image, disk=grant, text=size, peer=peer, display=display,
                  keyboard=keyboard)
    else:
        image = ports.link(work, arch, image, work/"board.o", False, pair(work), size, peer,
                           disk=grant, display=display, keyboard=keyboard)
    machine_image.inspect(work, arch, image)
    return image


def read_session(work, loader, harts, boot, *, arch="riscv64"):
    from oxbow import Volume, format_volume
    image = link_session(work, loader, harts, "volume-ro", arch=arch)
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
            (b"oxbow put tail discarded", b"volume read only\n"),
            (b"oxbow save copy", b"volume read only\n"),
            (b"prism unlink copy", b"volume read only\n"),
            (b"oxbow checkpoint", b"volume read only\n"),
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
        result = boot(arch, image, harts, b"\n".join(line for line, _ in rows), volume=disk)
        for line, response in rows:
            require(b"vesh> "+line+b"\n"+response in result, f"unexpected result for {line!r}")
        require(b"not printable" not in result and b"\x1b" not in result, "unsafe bytes on serial")
        require(original == disk.read_bytes(), "read session modified the volume")
        # Losing the last record rolls back only that file.
        disk.write_bytes(original[:9*4096]+bytes(4096)+original[10*4096:])
        result = boot(arch, image, harts, b"oxbow info\noxbow get tail\noxbow get copy",
                      volume=disk)
        require(b"generation=8  checkpoint=1" in result and b"get tail\nnot found\n" in result
                and b"get copy\nevening star\n" in result, "log replay did not stop at the gap")
        disk.write_bytes(bytes(8192)+original[8192:])
        result = boot(arch, image, harts, b"frame put saved\noxbow load copy\nframe show",
                      volume=disk)
        require(b"volume recovery failed\n" in result and b"frame show\nsaved\n" in result,
                "invalid checkpoints accepted or note lost")
        print(f"{arch} Oxbow read, replay, file permissions, checked load and Prism IPC passed")


def write_session(work, loader, harts, boot, *, arch="riscv64"):
    from oxbow import Volume, format_volume
    image = link_session(work, loader, harts, "volume-rw", arch=arch)
    with TemporaryDirectory(dir=work) as tmp:
        disk = Path(tmp)/"changes.raw"
        format_volume(disk, blocks=48, volume=72)
        rows = [
            (b'frame put "evening star"', b"12 bytes written"),
            (b"oxbow mkdir notes", 2),
            (b'oxbow save "notes/my note"', 3),
            (b'prism cp-ref "notes/my note" copy', 4),
            (b'oxbow put "notes/my note" twilight', 5),
            (b"oxbow get copy", b"evening star"),
            (b'oxbow get "notes/my note"', b"twilight"),
            (b"prism xmv copy old", 6),
            (b'prism unlink "notes/my note"', 7),
            (b"oxbow remove notes", 8),
            (b"oxbow mkdir dir", 9),
            (b"oxbow reflink old dir/twin", 10),
            (b"oxbow rename dir/twin dir/star", 11),
            (b'oxbow put dir/empty ""', 12),
            (b'oxbow put dir/b "a\\nb"', 13),
            (b"oxbow remove dir", b"change denied"),
            (b"oxbow put / nope", b"change denied"),
            (b"prism cp-ref old old", b"change denied"),
            (b"prism xmv dir dir/sub", b"change denied"),
            (b"oxbow save old extra", b"unknown command or arguments"),
            (b"oxbow put dir/e $value", b"unknown command or arguments"),
            (b"frame unmap", b"[console:rw | frame:unmapped | oxbow:rw]"),
            (b"oxbow remove old", b"frame unavailable"),
            (b"frame map", b"[console:rw | frame:rw | oxbow:rw]"),
            (b"frame show", b"evening star"),
            (b"prism vscan e", b"matches=2 0 2"),
            (b"oxbow info", b"Oxbow  volume=72  blocks=48  generation=13  checkpoint=9  retire=0"),
        ]
        result = boot(arch, image, harts, b"\n".join(line for line, _ in rows),
                      volume=disk, writable=True)
        for line, response in rows:
            if isinstance(response, int):
                response = f"committed generation={response}".encode()
            require(b"vesh> "+line+b"\n"+response+b"\n" in result,
                    f"unexpected result for {line!r}, output {result[-1380:]!r}")
        with Volume(disk, background=False) as fs:
            require(fs.generation == 13 and fs.checkpoint_generation == 9
                    and [e.name for e in fs.list()] == [b"dir", b"old"]
                    and fs.read("dir/empty") == b"" and fs.read("dir/b") == b"a\nb"
                    and fs.read("old") == fs.read("dir/star") == b"evening star"
                    and fs.stat("dir/star").pages == fs.stat("old").pages,
                    "independent mount did not recover the guest journal")
        result = boot(arch, image, harts,
                      b"oxbow load dir/star\nprism vscan e\noxbow checkpoint\noxbow info",
                      volume=disk, writable=True)
        require(b"12 bytes loaded\n" in result and b"matches=2 0 2\n" in result
                and b"generation=13  checkpoint=13" in result, "guest reboot lost data")
        raw = disk.read_bytes()
        require(raw[:4096] == raw[4096:8192], "guest checkpoint slots disagree")

        # Applying a draft updates only the frame, even with a writable
        # volume. Persist once and check that the shared clone is unchanged.
        result = boot(arch, image, harts,
                      b"oxbow load dir/star\nfolio\ns\x0fframe show\noxbow get dir/star",
                      volume=disk, writable=True)
        require(b"frame show\nevening stars\n" in result and b"oxbow get dir/star\nevening star\n" in result
                and disk.read_bytes() == raw, "Folio application wrote to disk")
        result = boot(arch, image, harts, b"oxbow load dir/star\nfolio\ns\x0ffolio\n!\x03oxbow save dir/star",
                      volume=disk, writable=True)
        require(b"Folio  discarded\n" in result and b"committed generation=14\n" in result,
                "Folio and Oxbow save disagreed")
        with Volume(disk, background=False) as fs:
            require(fs.generation == 14 and fs.read("dir/star") == b"evening stars"
                    and fs.read("old") == b"evening star", "draft changed a sibling clone")

        # With one data block the removed page is pinned by a log record.
        # A full checkpoint makes it available for the next generation.
        disk = Path(tmp)/"tight.raw"
        format_volume(disk, blocks=11, volume=73)
        with Volume(disk, background=False) as fs:
            fs.write("temp", b"old")
            fs.remove("temp")
        result = boot(arch, image, harts,
                      b"oxbow put blocked data\noxbow checkpoint\noxbow put saved after",
                      volume=disk, writable=True)
        require(b"no free block," in result and b"checkpoint generation=3\n" in result
                and b"committed generation=4\n" in result, "retention or reclamation failed")
        with Volume(disk, background=False) as fs:
            require(fs.read("saved") == b"after" and fs.generation == 4
                    and len(fs.list()) == 1, "unexpected file after reuse")
        print(f"{arch} Oxbow commit, journal wrap, immutable clones, reboot and reuse passed")


def failure_session(work, loader, harts, command, retired, *, arch="riscv64"):
    """Exercise ordering at the actual sector boundary with QEMU blkdebug."""
    from oxbow import BLOCK, Volume, format_volume

    image = link_session(work, loader, harts, "volume-rw", arch=arch)

    def run(disk, fail, expected):
        trace = disk.with_suffix(".trace")
        with attach(disk, arch=arch, writable=True) as (args, fds):
            if fail is not None:
                # Fail only the selected LBA. All prior requests really reach
                # the backing store. Leave later requests observable.
                raw = args.index("-blockdev", args.index("-blockdev")+1)
                args[raw+1] = args[raw+1].replace("file=source", "file=controlled")
                args[raw:raw] = ["-blockdev", "driver=blkdebug,image=source,node-name=controlled,"
                                 "inject-error.0.event=write_aio,inject-error.0.once=on,"
                                 f"inject-error.0.sector={fail*8},inject-error.0.errno=5"]
            result = subprocess.run([*command(arch, image, harts), *args, "-trace",
                                     f"enable=virtio_blk_handle_write,file={trace}"],
                                    pass_fds=fds, timeout=180, stdout=subprocess.PIPE,
                                    input=b"frame put example\noxbow save record\noxbow info\n"
                                          b"frame show\nexit\n")
        out = result.stdout
        require(result.returncode == (33 if arch == "x86_64" else 0)
                and out.startswith(SPLASH.read_bytes()) and out.endswith(retired)
                and b"frame show\nexample\n" in out, f"unexpected shutdown {out[-200:]!r}")
        if fail is not None:
            require(b"write status uncertain, reboot to recover\n" in out
                    and b"reboot to recover volume\n" in out and b"committed" not in out,
                    f"guest acknowledged failed write to {fail}")
        writes = [(int(sector), int(count)) for sector, count in
                  re.findall(r"\bsector (\d+) nsectors (\d+)", trace.read_text())]
        require(writes == [(lba*8, 8) for lba in expected], f"unexpected writes {writes!r}")

    with TemporaryDirectory(dir=work) as tmp:
        disk = Path(tmp)/"cuts.raw"
        format_volume(disk, blocks=32, volume=39)
        before = disk.read_bytes()
        for fail, writes in ((10, [10]), (2, [10, 2])):
            disk.write_bytes(before)
            run(disk, fail, writes)
            with Volume(disk, background=False) as fs:
                require(fs.generation == 1 and not fs.list(), "incomplete transaction exposed")
            expected = bytearray(before)
            if fail == 2:
                expected[10*BLOCK:10*BLOCK+7] = b"example"
            require(disk.read_bytes() == expected, "write escaped the staged data page")
        disk.write_bytes(before)
        with Volume(disk, background=False) as fs:
            for i in range(8):
                fs.mkdir(f"d{i}")
        wrapped = disk.read_bytes()
        run(disk, 1, [1])
        require(disk.read_bytes() == wrapped, "journal wrapped before alternate checkpoint")
        with Volume(disk, background=False) as fs:
            require(fs.generation == 9 and len(fs.list()) == 8, "checkpoint failure lost commits")

        # All three newer roots depend on a damaged payload. Replacing
        # it with matching bytes must never resurrect those abandoned roots.
        disk.write_bytes(before)
        with Volume(disk, background=False) as fs:
            fs.write("abandoned", b"example")
            fs.mkdir("later")
            fs.mkdir("last")
        raw = bytearray(disk.read_bytes())
        raw[10*BLOCK] ^= 1
        disk.write_bytes(raw)
        run(disk, 3, [2, 3])
        raw[2*BLOCK:3*BLOCK] = bytes(BLOCK)
        require(disk.read_bytes() == raw, "data reused after failed retirement")
        run(disk, None, [3, 4, 10, 2])
        with Volume(disk, background=False) as fs:
            require(fs.generation == 2 and len(fs.list()) == 1 and fs.read("record") == b"example",
                    "damaged chain reappeared after reuse")
        print(f"{arch} failed data, commit, checkpoint and retirement writes preserved prior roots")


def sample_volume(work):
    from oxbow import Volume, format_volume
    sample = work/"evening.oxbow"
    format_volume(sample, blocks=64, volume=71)
    with Volume(sample, background=False) as fs:
        fs.write("greeting", b"evening star")
        fs.write("splash", SPLASH.read_bytes())
        fs.write("welcome", b"Nocturne 0.1.0\nTry 'oxbow load greeting', then 'prism vscan e'.\n")
        fs.checkpoint()
    return sample


def portable(work, loader, harts, command, *, arch="riscv64", display=False, keyboard=False):
    """Create the two disk-specific kernels and a disposable example filesystem."""
    from hashlib import sha256
    boards = [link_session(work, loader, harts, grant, arch=arch, display=display, keyboard=keyboard)
              for grant in ("volume-ro", "volume-rw")]
    if arch == "x86_64":
        boards += [image.with_suffix(".elf") for image in boards]
    sample = sample_volume(work)
    launcher = work/"volume.py"
    hashes = {path.name: sha256(path.read_bytes()).hexdigest() for path in boards}
    require(command[-2] == "-kernel", "unexpected QEMU kernel argument")
    if keyboard:
        from guest_keyboard import device
        command = [*command[:-2], *device(arch, mmio_configured=True), *command[-2:]]
    launcher.write_text("#!/usr/bin/env python3\n"+(ROOT/"scripts/guest_disk.py").read_text()
                        +f"\n\nif __name__ == '__main__':\n    raise SystemExit(standalone({command[:-1]!r}, {hashes!r}, {arch!r}))\n")
    launcher.chmod(0o755)
    return [*boards, launcher, sample]


def interchange(base, boot, *, harts=1):
    """Pass a single volume between boards without a host rewrite or mount."""
    from oxbow import Volume, format_volume

    with TemporaryDirectory(dir=base) as tmp:
        path = Path(tmp)/"handoff.raw"
        format_volume(path, blocks=32, volume=99)

        def session(arch, commands, expected, *, writable=True):
            kind = "volume-rw" if writable else "volume-ro"
            image = base/arch/(kind+(".bin" if arch == "x86_64" else ".elf"))
            output = boot(arch, image, harts if arch == "riscv64" else 1, commands,
                          volume=path, writable=writable)
            for needle in expected:
                require(needle+b"\n" in output, f"{arch} failed at {needle!r}: {output[-320:]!r}")

        session("riscv64", b'oxbow put note "evening star"', [b"committed generation=2"])
        session("aarch64", b"oxbow load note\nprism vscan e\nprism cp-ref note copy\noxbow put note moon",
                [b"matches=2 0 2", b"committed generation=3", b"committed generation=4"])
        session("x86_64", b"oxbow get note\noxbow get copy\nprism xmv copy original\noxbow checkpoint",
                [b"get note\nmoon", b"get copy\nevening star", b"committed generation=5",
                 b"checkpoint generation=5"])
        snapshot = path.read_bytes()
        session("riscv64", b"oxbow load original\nprism vscan e\noxbow get note\nprism unlink note",
                [b"matches=2 0 2", b"get note\nmoon", b"volume read only"], writable=False)
        require(path.read_bytes() == snapshot, "read-only handoff modified disk")
        with Volume(path, background=False) as fs:
            require(fs.generation == fs.checkpoint_generation == 5
                    and fs.read("note") == b"moon" and fs.read("original") == b"evening star",
                    "host mount disagrees with cross-architecture handoff")
    print("RV64 to Arm to x86 to RV64 Oxbow handoff and independent mount passed")

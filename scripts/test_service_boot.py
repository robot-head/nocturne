"""Boot an extra worker image without changing the selected release artifacts."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from boot_abi import verify
from guest_service import reduction
from rv64 import ROOT, require


def session(arch, image, harts, boot):
    commands = (b"frame scrub\nprism service\n"
                b'frame put "0,3,50,200,9,0\\n0,4,49,200,8,1\\n0,4,80,404,8,1"\n'
                b"prism service\nframe unmap\nprism service\nframe map\nprism service\n"
                b"frame put broken\nprism service\nprism service unexpected\n"
                b"frame put ababa\nvscan aba |>> vrel --count\n"
                b'frame put "9,1,18446744073709551615,100,0,0\\n0,2,75,301,1,2"\n'
                b'prism service\nframe put "<h1>Night</h1>"\nlumen\nframe scrub\nprism service\n')
    out = boot(arch, image, harts, commands)
    expected = (b'{"count":0,"sum":0}', b'{"count":2,"sum":130}', b'frame unavailable',
                b'{"count":2,"sum":130}', b'service rejected input', b'{"count":2,"sum":18446744073709551615}',
                b'{"count":0,"sum":0}')
    actual = tuple(block.split(b"\n", 1)[0] for block in out.split(b"vesh> prism service\n")[1:])
    require(actual == expected, f"{arch} wrong service result {actual!r}")
    require(b"prism service unexpected\nunknown command or arguments\n" in out
            and b'vscan aba |>> vrel --count\n{"count":2}\n' in out
            and b'lumen\nLumen  frame  page=1/1\n| # Night\n' in out, "worker lost scanner or reader isolation")
    print(f"{arch} compiled reductions, saturated sum, frame remap, failure and scanner recovery passed")


def full(work, arch, harts, loader, boot):
    from oxbow import Volume, format_volume
    from volume_boot import link_session
    image = link_session(work, loader, harts, "volume-ro", arch=arch)
    with TemporaryDirectory(dir=work) as tmp:
        disk = Path(tmp)/"metrics.raw"
        format_volume(disk, blocks=48, volume=71)
        with Volume(disk, background=False) as fs:
            fs.write("metrics", b"0,3,50,200,9,00\n"*256)
        out = boot(arch, image, harts, b"oxbow load metrics\nprism service\n", volume=disk)
    require(b'4096 bytes loaded\nvesh> prism service\n{"count":256,"sum":12800}\n' in out,
            f"{arch} full Oxbow frame reduction failed")
    print(f"{arch} 4096-byte service input via a read-only Oxbow mapping passed")


def test(work, arch, harts, loader, boot, compile_worker, link_tasks):
    folder = work/"service"
    folder.mkdir()
    for name in ("bootsh", "rv64" if arch == "riscv64" else "board"):
        for suffix in (".o", ".json"):
            shutil.copyfile(work/(name+suffix), folder/(name+suffix))
    pipe = reduction((ROOT/"examples/vesh/slow.vesh").read_bytes())
    compile_worker(folder, arch, pipe)
    verify(folder, arch)
    image = link_tasks(folder, arch, harts, loader)
    session(arch, image, harts, boot)
    full(folder, arch, harts, loader, boot)

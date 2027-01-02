"""Boot the private VirtIO link against an ephemeral loopback origin."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from guest_network import grant
from oxbow import Volume, format_volume
from rv64 import SPLASH, require
import terminal_boot
from test_guest_network import ARTICLE, fixture
from test_ramfb_terminal import reader_packet


def session(arch, image, harts, boot, *, disk=None, capture=None):
    with fixture() as (site, calls):
        link = grant(site, local=True)
        rows = [
            ("prism net-cap", "net:broker  GET "+site),
            ('prism fetch "'+site+'/"', "12 bytes fetched"),
            ("frame show", "evening star"),
            ('prism fetch "https://nocturne.invalid/"', "network request denied"),
            ("prism vscan e", "matches=2 0 2"),
            ("frame unmap", None),
            ('prism fetch "'+site+'/hidden"', "frame unavailable"),
            ("frame map", None),
            ('prism fetch "'+site+'/large"', "response exceeds 4096 bytes"),
            ("frame show", "evening star"),
            ('prism fetch "'+site+'/binary"', "4096 bytes fetched"),
            ("vscan AB |>> vrel --count", '{"count":16}'),
            ("prism vscan AB", "matches=16"+"".join(f" {65+i*256}" for i in range(16))),
        ]
        if disk:
            rows.append(("oxbow save bytes", "committed generation=2"))
        rows += [
            ('prism fetch "'+site+'/empty"', "0 bytes fetched"),
            ("frame show", ""),
        ]
        if disk:
            rows.append(("oxbow save empty", "committed generation=3"))
        rows += [
            ("frame put saved", "5 bytes written"),
            ('lumen "https://nocturne.invalid/"', "network request denied"),
            ('lumen "'+site+'/binary"', "Lumen  unsupported document"),
            ('lumen "'+site+'/reader"', "Lumen  "+site+"  page=1/1\n| # Evening & star\n"
                                       "| # Over the valley\n| Two stars.\n| Horizon"),
            ("frame show", "saved"),
        ]
        commands = "\n".join(line for line, _ in rows).encode("ascii")
        trace = boot(arch, image, harts, commands, broker=link, volume=disk,
                     writable=disk is not None, capture=capture, keyboard=capture is not None)
        require(link.closed.is_set() and link.pending is None, "guest network remained open")
        require(calls == ["/", "/large", "/binary", "/empty", "/binary", "/reader"],
                f"unexpected requests {calls!r}")
        require(link.last == 12, "unexpected transaction count")
        require(b" | net:broker" in trace and b"\x1b" not in trace, "invalid network session")
        rest = trace
        for line, expected in rows:
            _, found, rest = rest.partition(b"vesh> "+line.encode("ascii")+b"\n")
            require(found and (expected is None or rest.startswith(expected.encode("ascii")+b"\n")),
                    f"{arch} failed {line!r} near {rest[:170]!r}")
        if disk:
            with Volume(disk, background=False) as fs:
                require(fs.read("bytes") == bytes(range(256))*16 and fs.read("empty") == b"",
                        "network payload and committed file differ")
        if capture:
            # The physical UART alone has the supervisor diagnostics.
            # Replay every prompt and response up to the capture marker.
            first, _, body = trace.partition(b"vesh> ")
            body, marker, _ = body.rpartition(b"vesh> ")
            require(marker, "missing final prompt")
            login = b"".join(first.splitlines(keepends=True)[-5:])
            text = SPLASH.read_bytes()+login+marker+body+marker
            at = text.index(b"| Horizon\n")+len(b"| Horizon\n")
            packet = reader_packet(b"\2Evening & star\n\3Over the valley\n\1Two stars.\n\1Horizon\n",
                                   len(ARTICLE), origin=site.encode("ascii"))
            pixels = terminal_boot.render(arch, 4 | 2, text, [(at, packet)])
            require(capture.read_bytes() == terminal_boot.png(pixels),
                    "guest broker display and host renderer differ")
        print(f"{arch} network GET, origin denial, remap, fragments, empty response and Lumen passed")


def test(work, arch, harts, loader, boot, link_tasks):
    with TemporaryDirectory(dir=work) as tmp:
        root = Path(tmp)
        for name in ("bootsh", "worker", "rv64" if arch == "riscv64" else "board"):
            for suffix in (".o", ".json"):
                shutil.copyfile(work/(name+suffix), root/(name+suffix))
        image = link_tasks(root, arch, harts, loader, network=True)
        session(arch, image, harts, boot)
        disk = root/"download.oxbow"
        format_volume(disk, blocks=48, volume=71)
        image = link_tasks(root, arch, harts, loader, network=True, disk="volume-rw", display=True, keyboard=True)
        session(arch, image, harts, boot, disk=disk, capture=root/"download.png")

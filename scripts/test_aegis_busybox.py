"""Boot local, untouched Alpine busybox-static binaries on the Tier 1 boards."""
import os
from pathlib import Path
import tempfile
import unittest

from aegis_chronicle import Session
from aegis_elf import compile_pair, execute, link, prepare
from aegis_image import Image
from aegis_unpack import Unpacker
from aegis_vm import Result, TARGET
from astral_store import Store
from test_aegis_vm import fixture


@unittest.skipUnless(os.environ.get("AEGIS_BUSYBOX_ROOT"), "set AEGIS_BUSYBOX_ROOT to test Alpine")
class Distribution(unittest.TestCase):
    def test_static(self):
        base = Path(os.environ["AEGIS_BUSYBOX_ROOT"])
        with Unpacker() as guest:
            for name, (arch, *_) in TARGET.items():
                with self.subTest(arch=arch), tempfile.TemporaryDirectory() as tmp:
                    work = Path(tmp)
                    raw = (base/(arch+".busybox")).read_bytes()
                    root = fixture(work, guest, name, raw, tier=1)
                    compile_pair(work, arch)
                    with Store(work/"store") as store:
                        image = Image(store, root.hex(), tiers=1)
                        for large in ([False, True] if arch == "aarch64" else [False]):
                            self.commands(work, image, arch, large)

    def commands(self, work, image, arch, large):
        cases = [
            (["echo", "evening"], b"", b"evening\n"),
            (["printf", "%s %d\\n", "strata", "42"], b"", b"strata 42\n"),
            (["pwd"], b"", b"/\n"),
            (["uname", "-m"], b"", arch.encode()+b"\n"),
            (["cat", "/etc/passwd"], b"", b"guest:x:1234:100:Test:/:/bin/sh\n"),
            (["wc", "-c"], b"test\0payload", b"12\n"),
            (["sort"], b"zeta\nalpha\nbeta\n", b"alpha\nbeta\nzeta\n"),
            (["tr", "a-z", "A-Z"], b"strata", b"STRATA"),
            (["id", "-u"], b"", b"65534\n"),
        ]
        for argv, stdin, stdout in cases:
            with self.subTest(arch=arch, arm16=large, argv=argv):
                log = Session()
                files = ["/etc/passwd"] if argv[0] == "cat" else []
                _, plan, profile = prepare(image, argv, "/bin/busybox", stdin, arm16=large,
                                           files=files, trace=log)
                kernel = link(work, arch, plan, profile, arm16=large)
                self.assertEqual(execute(arch, kernel, 20, image.fuel, log), Result(0, stdout, b""))
                self.assertGreater(log.count, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

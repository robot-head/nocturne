"""Tier 1 with the stock musl loader and PIE programs from Alpine 3.22."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from aegis_chronicle import Session
from aegis_elf import compile_pair, execute, link, prepare
from aegis_image import Image
from aegis_unpack import Unpacker
from aegis_vm import TARGET, Result
from astral_store import Store
from test_aegis_vm import fixture


@unittest.skipUnless(os.environ.get("AEGIS_DYNAMIC_ROOT"), "set AEGIS_DYNAMIC_ROOT to test Alpine musl")
class Distribution(unittest.TestCase):
    def test_alpine(self):
        base = Path(os.environ["AEGIS_DYNAMIC_ROOT"])
        with Unpacker() as guest:
            for name, (arch, *_) in TARGET.items():
                with self.subTest(arch=arch), TemporaryDirectory() as tmp:
                    work = Path(tmp)
                    src = base/arch
                    files = [(f"lib/ld-musl-{arch}.so.1", (src/"musl").read_bytes(), 0o755),
                             ("bin/tree", (src/"tree").read_bytes(), 0o755),
                             ("bin/sed", (src/"sed").read_bytes(), 0o755)]
                    root = fixture(work, guest, name, b"unused", tier=1, extra=files)
                    compile_pair(work, arch)
                    with Store(work/"store") as store:
                        image = Image(store, root.hex(), tiers=1)
                        for large in ([False, True] if arch == "aarch64" else [False]):
                            with self.subTest(arm16=large):
                                self.commands(work, image, arch, large)

    def commands(self, work, image, arch, large):
        def run(name, args, *, stdin=b"", files=(), trace=None):
            _, plan, profile = prepare(image, args, "/bin/"+name, stdin, arm16=large,
                                       files=files, trace=trace)
            self.assertEqual(plan.text >> 62, 1)
            self.assertTrue(0x400000 <= plan.entry < plan.loader_seal <= 0x500000)
            self.assertTrue(0x500000 < plan.program < plan.program_seal < plan.brk)
            kernel = link(work, arch, plan, profile, arm16=large)
            return execute(arch, kernel, 30, image.fuel, trace)

        version = run("tree", ["--version"])
        self.assertEqual((version.status, version.stderr), (0, b""))
        self.assertIn(b"tree v2.2.1", version.stdout)
        path = work/f"sed-{large}.ncr"
        session = Session()
        for replay in (False, True):
            if replay:
                session = Session.load(path, session.root.hex())
            response = run("sed", ["s/orbit/eclipse/g"], stdin=b"orbit\nsecond orbit\n", trace=session)
            self.assertEqual(response, Result(0, b"eclipse\nsecond eclipse\n", b""))
            if not replay:
                session.write(path)
        result = run("sed", ["s/guest/vesh/", "/etc/passwd"], files=["/etc/passwd"])
        self.assertEqual(result, Result(0, b"vesh:x:1234:100:Test:/:/bin/sh\n", b""))


if __name__ == "__main__":
    unittest.main(verbosity=2)

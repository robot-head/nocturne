"""Optional round trip with the stock Debian weston-simple-shm client."""
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from aegis_image import Image
from aegis_oci import ANNO, project
from aegis_unpack import DIRECTORY, Node
from aegis_vm import run
from astral_store import Publisher, Store, initialize
from prism_vault import Vault
from vpkg import write

INTERPRETER = {"x86_64": "lib64/ld-linux-x86-64.so.2",
               "aarch64": "lib/ld-linux-aarch64.so.1",
               "rv64": "lib/ld-linux-riscv64-lp64d.so.1"}


def weston(path, arch, root):
    loader = INTERPRETER[arch]
    triple = "riscv64" if arch == "rv64" else arch
    lib = root/"usr/lib"/(triple+"-linux-gnu")
    files = {b"lib": DIRECTORY, b"bin": DIRECTORY}
    if arch == "x86_64":
        files[b"lib64"] = DIRECTORY

    def add(name, src):
        files[name.encode()] = Node(0, 0o755, 0, 0, src.read_bytes())

    add("bin/weston-simple-shm", root/"usr/bin/weston-simple-shm")
    add(loader, lib/Path(loader).name)
    for name in ("libc.so.6", "libffi.so.8", "libwayland-client.so.0"):
        add("lib/"+name, lib/name)
    config = {"Entrypoint": ["/bin/weston-simple-shm"], "Env": ["LD_LIBRARY_PATH=/lib"]}
    # Rendering sixty frames under TCG can take more than one guest CPU
    # second. The signed request stays within the default admission limit.
    limits = {ANNO+"tier": "2", ANNO+"fuel": str(4 << 20)}
    pkg = project(files, arch, "sha256:"+"a"*64, config, limits,
                  "@test/weston", "1.0.0")
    key = path/"keys"
    key.mkdir(mode=0o700)
    data = BytesIO()
    with Vault(key) as vault:
        vault.run("create", "demo")
        initialize(path/"db", [Publisher(vault.run("public", "demo"), 0)], arch=arch)
        write(data, pkg, vault, "demo", 0)
    with Store(path/"db") as store:
        store.stage(data.getvalue())


class Wayland(unittest.TestCase):
    @unittest.skipUnless("AEGIS_WESTON" in os.environ, "set AEGIS_WESTON, AEGIS_KERNEL and AEGIS_ARCH")
    def test_roundtrip(self):
        base = Path(self.enterContext(TemporaryDirectory()))
        weston(base, os.environ["AEGIS_ARCH"], Path(os.environ["AEGIS_WESTON"]))
        with Store(base/"db") as store:
            result = run(Image(store, 1), Path(os.environ["AEGIS_KERNEL"]), wayland=True,
                         stage2=os.environ.get("AEGIS_STAGE2") == "1")
        self.assertEqual(result.status, 0, result.stderr)
        self.assertIn(b"simple-shm exiting", result.stderr)
        view = result.surface
        self.assertEqual((view.width, view.height, view.tint), (250, 250, 0xf4ac51))
        self.assertEqual(len(view.rgba), 250000)
        self.assertEqual(view.rgba[3::4], bytes([255])*62500)
        self.assertGreater(len(set(view.rgba)), 50)

    @unittest.skipUnless("AEGIS_WESTON" in os.environ and os.environ.get("AEGIS_STAGE2") != "1",
                         "VirtIO display port needs direct QEMU and AEGIS_WESTON")
    def test_stream(self):
        base = Path(self.enterContext(TemporaryDirectory()))
        weston(base, os.environ["AEGIS_ARCH"], Path(os.environ["AEGIS_WESTON"]))
        from blake3 import blake3
        frames = []

        def present(view):
            self.assertEqual((view.width, view.height, view.tint), (250, 250, 0xf4ac51))
            frames.append(blake3(view.rgba).digest())
            return len(frames) < 60

        with Store(base/"db") as store:
            result = run(Image(store, 1), Path(os.environ["AEGIS_KERNEL"]),
                         wayland=True, on_frame=present)
        self.assertEqual(result.status, 0, result.stderr)
        self.assertEqual(len(frames), 60)
        self.assertGreater(len(set(frames)), 1)
        self.assertEqual(frames[-1], blake3(result.surface.rgba).digest())


if __name__ == "__main__":
    unittest.main()

"""Signed GPU requests, synthetic board firmware and a fixed Vulkan worker."""
from io import BytesIO
import json
import os
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest

from aegis_gpu import connect
from aegis_image import Image
from aegis_oci import ANNO, project
from aegis_unpack import DIRECTORY, Node
from astral_cli import subdirectory
from astral_firmware import ADA, APPLE, build
from astral_store import Publisher, Store, initialize
from gpu_grant import DEVICES
from prism_vault import Vault
from rv64 import ROOT, zig
from test_identity import invoke
from vpkg import write


def fixture(base, device, binary):
    """No vendor material or external images are required for the board tests."""
    arch, target = ("x86_64", "ad102") if device == "ad102" else ("aarch64", "t8132")
    demo = Node(0, 0o755, 0, 0, binary)
    files = {b"bin": DIRECTORY, b"bin/compute": demo}
    config = {"Entrypoint": ["/bin/compute"],
              "Env": ["NOCTURNE_GPU_FD=99", "NOCTURNE_GPU=other"]}
    limits = {ANNO+"tier": "2", ANNO+"gpu": str(DEVICES[device])}
    pkg = project(files, arch, "sha256:"+"b"*64, config, limits, "@test/compute", "1.0.0")
    src = base/"handoff"
    src.mkdir()
    if device == "ad102":
        for n, name in enumerate(ADA):
            (src/name).write_bytes(bytes([n+1])*4097)
    else:
        manifest = ["chip = 0x8132"]
        for n, name in enumerate(APPLE):
            manifest.append(f"{name} = {{ stream = {n}, base = {65536*(n+1)} }}")
            (src/(name+".bin")).write_bytes(bytes([9+n])*16384)
        (src/"handoff.toml").write_text("\n".join(manifest))
    with subdirectory(src) as directory:
        firmware = build(directory, target, "1.0.0")
    keys = base/"keys"
    keys.mkdir(mode=0o700)
    with Vault(keys) as vault:
        vault.run("create", "demo")
        initialize(base/"db", [Publisher(vault.run("public", "demo"), 0)], arch=arch)
        with Store(base/"db") as store:
            for payload in (pkg, firmware):
                data = BytesIO()
                write(data, payload, vault, "demo", 0)
                pin = store.stage(data.getvalue())[0].manifest.root.hex()
    return pin, src if device == "agx" else None


def job(serial, op, width, data):
    return struct.pack(f"<4s{3+len(data)}I", b"NGP1", serial, op, width, *data)


class Device(unittest.TestCase):
    def test_endpoints(self):
        for name, mask in DEVICES.items():
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                base = Path(tmp)
                pin, src = fixture(base, name, b"dummy")
                db = base/"db"
                info = json.loads(invoke("aegis", "inspect", "--store", db, "1"))
                self.assertEqual(info["gpu_request"], mask)
                self.assertFalse(info["gpu"])
                with Store(db) as store:
                    for grant in (0, 3-mask):
                        with self.assertRaises(ValueError):
                            Image(store, 1, gpu=grant)
                    image = Image(store, 1, gpu=mask)
                    control = image.control([])
                    self.assertIn(b"NOCTURNE_GPU_FD=4\0", control)
                    self.assertNotIn(b"NOCTURNE_GPU_FD=99", control)
                    with self.assertRaises(FileNotFoundError), connect(image, "0"*64, src):
                        self.fail("missing firmware accepted")
                    with connect(image, pin, src) as stream:
                        for serial, request, out in (
                            (1, job(1, 1, 5, (3, 4, 2, 8, 1)), (0, 3, 7, 9, 17)),
                            (2, job(2, 2, 2, range(1, 9)), (19, 22, 43, 50))):
                            for byte in request[:-1]:
                                self.assertIsNone(stream.feed(bytes([byte])))
                            response = stream.feed(request[-1:])
                            stamp = serial if name == "ad102" else serial*256
                            self.assertEqual(struct.unpack(f"<4s{3+len(out)}I", response),
                                             (b"NGR1", serial, stamp, 4*len(out), *out))
                        stream.finish(0)
                    self.assertFalse(stream.channel.online)
                    self.assertIsNone(stream.channel.loan)
                    with self.assertRaises(ValueError), connect(image, pin, src) as bad:
                        bad.feed(job(1, 1, 1, [3])+job(2, 1, 1, [1]))
                    with self.assertRaises(ValueError), connect(image, pin, src) as bad:
                        bad.feed(b"NGP1")
                        bad.finish(0)

    @unittest.skipUnless(os.environ.get("AEGIS_ARCH") in ("aarch64", "x86_64") and os.environ.get("AEGIS_KERNEL"),
                         "set AEGIS_ARCH and AEGIS_KERNEL for the emulated Linux compute client")
    def test_linux(self):
        arch = os.environ["AEGIS_ARCH"]
        device = "agx" if arch == "aarch64" else "ad102"
        base = Path(self.enterContext(TemporaryDirectory()))
        subprocess.run([*zig(), "cc", "-Os", "-static", "-s", "-target", arch+"-linux-musl",
                        ROOT/"aegis/examples/gpu.c", "-o", base/"example"], check=True)
        pin, src = fixture(base, device, (base/"example").read_bytes())
        args = ["aegis", "run", "--store", base/"db", "--kernel", os.environ["AEGIS_KERNEL"], "1"]
        invoke(*args, status=125)
        args.extend(["--gpu-model", device, "--gpu-firmware", pin])
        if src:
            args.extend(["--gpu-handoff", src])
        self.assertEqual(invoke(*args), f"{device} offsets 0 3 7 9 17\nproduct 19 22 43 50\n".encode())


if __name__ == "__main__":
    unittest.main()

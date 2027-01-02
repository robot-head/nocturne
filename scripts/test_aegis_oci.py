"""Generate local, digest-pinned OCI fixtures. Do not unpack into a host directory."""
import gzip
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import unittest

from aegis_oci import (ANNO, ARCH, BOM, CONFIG, MANIFEST, TAG, build, document, dump, engine,
                       process, select)
from aegis_unpack import LAYER, Unpacker
from astral_store import Publisher, Store, initialize
from prism_vault import Vault
from vpkg import write


def tar(items):
    output = BytesIO()
    with tarfile.open(fileobj=output, mode="w:", format=tarfile.PAX_FORMAT) as layer:
        for name, data, mode in items:
            info = tarfile.TarInfo(name)
            if isinstance(data, tuple):
                info.type, info.linkname = data
                data = b""
            elif data is None:
                info.type, data = tarfile.DIRTYPE, b""
            info.mode = mode
            info.size = len(data)
            layer.addfile(info, BytesIO(data))
    return output.getvalue()


def digest(data):
    return "sha256:"+sha256(data).hexdigest()


def layout(root, inputs, *, arch="amd64", tier=2, cmd=None, extra=None, user="0"):
    blobs = root/"blobs"/"sha256"
    blobs.mkdir(parents=True, exist_ok=True)
    (root/"oci-layout").write_bytes(dump(dict(imageLayoutVersion="1.0.0")))

    def put(media, data):
        key = digest(data)
        (blobs/key[7:]).write_bytes(data)
        return dict(mediaType=media, size=len(data), digest=key)

    layers = []
    for ext, data in inputs:
        if ext == "+gzip":
            data = gzip.compress(data, mtime=0)
        elif ext == "+zstd":
            data = subprocess.check_output(["zstd", "-q", "-c"], input=data)
        layers.append(put(LAYER+ext, data))
    config = dict(architecture=arch, os="linux",
                  rootfs=dict(type="layers", diff_ids=[digest(d) for _, d in inputs]),
                  config=dict(Entrypoint=["/bin/busybox"], Cmd=cmd or ["echo", "nocturne"],
                              WorkingDir="/", Env=["PATH=/bin"], User=user,
                              ExposedPorts={"8080/tcp": {}}))
    annotations = {ANNO+"tier": str(tier), **(extra or {})}
    manifest = dict(schemaVersion=2, mediaType=MANIFEST, config=put(CONFIG, dump(config)),
                    layers=layers, annotations=annotations)
    desc = put(MANIFEST, dump(manifest))
    desc.update(platform=dict(os="linux", architecture=arch), annotations={TAG: "nightly"})
    (root/"index.json").write_bytes(dump(dict(schemaVersion=2, manifests=[desc])))
    return desc


class Layers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guest = cls.enterClassContext(Unpacker())

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def import_image(self):
        return build(self.root, "x86_64", "nightly", "@test/aegis", "1.0.0", self.guest)

    def test_image(self):
        old = tar([("bin", None, 0o755), ("bin/busybox", b"old", 0o755),
                   ("var/lower", b"gone", 0o644), ("etc/old", b"gone", 0o644)])
        new = tar([("bin/busybox", b"new", 0o6755), ("bin/.wh.busybox", b"", 0),
                   ("bin/sh", (tarfile.SYMTYPE, "busybox"), 0o777),
                   ("etc/.wh.old", b"", 0), ("var/current", b"ok", 0o644),
                   ("var/.wh..wh..opq", b"", 0), ("bin/copy", (tarfile.LNKTYPE, "bin/busybox"), 0)])
        desc = layout(self.root, [("+gzip", old), ("+zstd", new)])
        image = self.import_image()
        doc = document(image.read("oci.json"))
        self.assertEqual(doc["manifest"], desc["digest"])
        self.assertEqual(doc["root"], image.index.nodes[b"rootfs"].hex())
        wire = image.read("oci.cbom")
        self.assertEqual(BOM.unpack(wire), (bytes.fromhex(doc["root"])[:16], 256, 1 << 20, 2, 0, 0))
        self.assertEqual(engine().call("admit", wire, bytes.fromhex(doc["root"]), 256, 1 << 20, 2, 0, 0), 2)
        self.assertTrue(all(e.mode == (13 if e.directory else 1) for e in image.index.entries.values()))
        self.assertEqual(image.read("rootfs/files/bin/busybox"), b"new")
        self.assertEqual(image.read("rootfs/files/bin/copy"), b"new")
        self.assertEqual(image.read("rootfs/files/var/current"), b"ok")
        self.assertEqual(image.read("rootfs/files/bin/sh"), b"busybox")
        self.assertNotIn(b"rootfs/files/etc/old", image.index.entries)
        self.assertNotIn(b"rootfs/files/var/lower", image.index.entries)
        self.assertIn(b'["bin/busybox",33261,0,0]', image.read("rootfs/metadata"))
        folder = self.root/"keys"
        folder.mkdir(mode=0o700)
        with Vault(folder) as keys:
            keys.run("create", "test")
            data = BytesIO()
            write(data, image, keys, "test", 42)
            initialize(self.root/"store", [Publisher(keys.run("public", "test"), 0)], arch="x86_64")
        with Store(self.root/"store") as store:
            pkg, added = store.stage(data.getvalue())
            self.assertTrue(added)
            self.assertEqual(pkg.manifest.identity.cbom, 0)
            self.assertEqual(pkg.manifest.kind, "sysroot")
            self.assertFalse(store.stage(data.getvalue())[1])
            with self.assertRaises(PermissionError):
                store.activate(pkg.number)

    def test_layer_checks(self):
        layer = tar([("x"*155, b"ok", 0o644)])
        def apply(raw, diff=None, remaining=1 << 20):
            return self.guest.apply({}, LAYER, raw, sha256(raw).digest() if diff is None else diff, remaining)
        tree, n = apply(layer)
        self.assertEqual(n, len(layer))
        self.assertIn(b"x"*155, tree)
        for bad in (layer[:-1], layer[:512], b"X"+layer[1:], layer+b"nonzero"+bytes(505)):
            with self.assertRaises(ValueError):
                apply(bad)
        with self.assertRaises(ValueError):
            apply(layer, bytes(32))
        with self.assertRaises(ValueError):
            apply(layer, remaining=len(layer)-1)
        for data in (gzip.compress(layer)[:-3], gzip.compress(layer)+b"more"):
            with self.assertRaises(ValueError):
                self.guest.apply({}, LAYER+"+gzip", data, sha256(layer).digest(), 1 << 20)
        for key, data in (("a", (tarfile.CHRTYPE, "")), ("../no", b""), ("/tmp/no", b""),
                          ("x/.wh...", b""), ("a\\b", b""), ("b", (tarfile.LNKTYPE, "no"))):
            with self.assertRaises(ValueError, msg=key):
                apply(tar([(key, data, 0o755)]))
        for rows in ((("p", b"1", 1), ("p", b"2", 1)),
                     (("p", (tarfile.SYMTYPE, "/"), 1), ("p/write", b"a", 1))):
            with self.assertRaises(ValueError):
                apply(tar(rows))

    def test_platform_and_identity(self):
        for machine, arch in ARCH.items():
            desc = layout(self.root, [("", tar([("one", b"data", 0o600)]))], arch=machine)
            image = build(self.root, arch, desc["digest"], "@test/import", "2.1.0", self.guest)
            self.assertEqual(document(image.read("oci.json"))["arch"], arch)
            with self.assertRaises(ValueError):
                select(dict(schemaVersion=2, manifests=[desc, desc]), arch, None)
        with self.assertRaises(ValueError):
            self.import_image()
        for invalid in (dict(User="../x"), dict(Env=["A=X", "A=Y"]),
                        dict(WorkingDir="relative"), dict(ExposedPorts={"0/tcp": {}})):
            with self.assertRaises(ValueError):
                process(invalid)
        with self.assertRaises(ValueError):
            document(b'{"a":1,"a":1}')

    def test_pins(self):
        blob = tar([("bin/app", b"demo", 0o755)])
        layout(self.root, [("", blob)], extra={ANNO+"net": "all"})
        with self.assertRaises(ValueError):
            self.import_image()
        layout(self.root, [("", blob)])
        path = self.root/"blobs"/"sha256"/sha256(blob).hexdigest()
        path.write_bytes(blob[::-1])
        with self.assertRaises(ValueError):
            self.import_image()
        path.rename(self.root/"sibling")
        path.symlink_to(self.root/"sibling")
        with self.assertRaises(OSError):
            self.import_image()

    def test_gpu_request(self):
        layer = tar([("bin/app", b"app", 0o755)])
        for machine, gpu in (("arm64", 2), ("amd64", 1)):
            desc = layout(self.root, [("", layer)], arch=machine, extra={ANNO+"gpu": str(gpu)})
            image = build(self.root, ARCH[machine], desc["digest"], "@test/gpu", "1.0.0", self.guest)
            wire = image.read("oci.cbom")
            root = image.index.nodes[b"rootfs"]
            self.assertEqual(BOM.unpack(wire)[4], gpu)
            for mask in (0, 1, 2):
                admitted = engine().call("admit", wire, root, 256, 1 << 20, 2, mask, 0)
                self.assertEqual(admitted, 2 if mask == gpu else 0)
        for machine, tier, gpu in (("amd64", 1, 1), ("amd64", 2, 2), ("arm64", 2, 1),
                                   ("riscv64", 2, 1), ("amd64", 2, 3), ("amd64", 2, 256)):
            desc = layout(self.root, [("", layer)], arch=machine, tier=tier, extra={ANNO+"gpu": str(gpu)})
            with self.assertRaises(ValueError):
                build(self.root, ARCH[machine], desc["digest"], "@test/gpu", "1.0.0", self.guest)


if __name__ == "__main__":
    unittest.main(verbosity=2)

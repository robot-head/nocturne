"""Local, synthetic firmware only. Never require a vendor binary or PCI device."""
import json
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
import unittest

from astral_cli import subdirectory
from astral_firmware import ADA, APPLE, Bundle, DESCRIPTOR, Window, attest, build, stage
from astral_manifest import load
from astral_store import Store
from castore import Archive, encode
from castore_hash import digest
from rtkit import Kind, Mailbox
from test_identity import invoke


class Firmware(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.ring = root/"keys"
        cls.ring.mkdir(mode=0o700)
        vault = ("prism", "--vault", cls.ring, "vault", "--key=builder")
        invoke(*vault, "--action=create")
        cls.public = root/"public.npb"
        cls.public.write_bytes(invoke(*vault, "--action=public"))

    def setUp(self):
        self.work = Path(self.enterContext(TemporaryDirectory()))
        self.store = self.work/"store"
        self.src = self.work/"files"
        self.src.mkdir()
        self.ada = {part: bytes([i+1])*(4097+i) for i, part in enumerate(ADA)}
        for part, data in self.ada.items():
            (self.src/part).write_bytes(data)
        handoff = ["chip = 0x8132"]
        for i, role in enumerate(APPLE):
            handoff.append(f"{role} = {{ stream = {i}, base = {65536*(i+1)} }}")
            (self.src/(role+".bin")).write_bytes(bytes([i+12])*16384)
        (self.src/"handoff.toml").write_text("\n".join(handoff))

    def install(self, target, arch):
        invoke("astral", "init", self.store, "--publisher", self.public, "--arch", arch)
        raw = invoke("astral", "firmware", "--source", self.src, "--target", target,
                     "--vault", self.ring, "--key", "builder")
        info = json.loads(invoke("prism", "--store", self.store, "astral", "import", data=raw))
        self.assertTrue(info["added"])
        self.check = ("astral", "firmware-check", "--store", self.store, "--root", info["root"],
                      "--target", target)
        return info["root"]

    def test_signed_ad102(self):
        root = self.install("ad102", "x86_64")
        report = json.loads(invoke(*self.check, "--window", "5", "9", "1", "0x1000", "24576"))
        self.assertEqual((report["target"], report["root"]), ("ad102", root))
        self.assertEqual([item["iova"] for item in report["parts"]], [4096, 12288, 20480])
        self.assertNotIn("radix3", report)
        prefix = (*self.check, "--radix3", "--window", "5", "9", "1", "0x1000")
        full = json.loads(invoke(*prefix, "36864"))
        table = pack("<Q4088xQ4088xQQ4080x", 0x8000, 0x9000, 0x1000, 0x2000)
        self.assertEqual(full.pop("radix3"), dict(address=0x7000, pages=3, blake3=digest(table).hex()))
        self.assertEqual(full, report)
        invoke(*prefix, "32768", status=2)
        with Store(self.store) as store:
            fw = Bundle(store, root, "ad102")
            item = fw.package.manifest
            self.assertEqual((item.identity.cbom, item.kind, item.entry), (0, "data", None))
            self.assertEqual(report["firmware"], fw.package.tree.index.nodes[b"firmware"].hex())
            for part in fw.stage(Window(5, 9, 1, 4096, 24576)):
                self.assertEqual(part.pages[:part.size], self.ada[part.role])
                self.assertEqual(part.pages[part.size:], bytes(8192-part.size))
            with self.assertRaises(ValueError):
                fw.stage(Window(5, 9, 1, 4096, 20480))
            for pin, target in (("1", "ad102"), ("current", "ad102"), (root, "t8132")):
                with self.assertRaises(ValueError):
                    Bundle(store, pin, target)

    def test_signed_apple(self):
        root = self.install("t8132", "aarch64")
        report = json.loads(invoke(*self.check, "--source", self.src))
        self.assertEqual([p["role"] for p in report["parts"]], list(APPLE))
        invoke(*self.check, "--source", self.src, "--radix3", status=2)
        with Store(self.store) as store:
            fw = Bundle(store, root, "t8132")
            self.assertEqual(fw.package.tree.index.entries[b"firmware/ans.nfw"].size, 64)
            self.assertEqual(len(fw.package.tree.index.entries), 6)
            mailbox = Mailbox()
            self.assertEqual(mailbox.start_ans(fw, self.src_fd, 1, 0x400000).kind, Kind.SEND)
            self.assertEqual(mailbox.stream, 0)
            (self.src/"ans.bin").write_bytes(bytes(16384))
            with self.assertRaises(ValueError):
                Mailbox().start_ans(fw, self.src_fd, 1, 0x400000)

    def test_ans_volume(self):
        root = self.install("t8132", "aarch64")
        image = self.work/"oxbow"
        command = ("oxbow", image, "--ans-model", self.store, root, self.src)
        invoke("oxbow", image, "new", "--blocks", "64")
        content = bytes(range(256))*97
        invoke(*command, "put", "data", data=content)
        self.assertEqual(invoke(*command, "get", "data"), content)
        self.assertEqual(invoke(*command, "checkpoint"), b"2\n")
        self.assertEqual(invoke("oxbow", image, "get", "data"), content)
        (self.src/"ans.bin").write_bytes(bytes(16384))
        invoke(*command, "put", "data", data=b"stale handoff", status=1)
        self.assertEqual(invoke("oxbow", image, "get", "data"), content)

    @property
    def src_fd(self):
        return self.enterContext(subdirectory(self.src))

    def test_structure(self):
        archive = build(self.src_fd, "ad102", "1.2.3")
        item = load(archive)
        self.assertEqual(len(item.files), 3)
        raw = {k: (row.mode, archive.read(k) if not row.directory else b"")
               for k, row in archive.index.entries.items()}
        def update(path, data, mode=1):
            items = {**raw, path: (mode, data)}
            return Archive(encode((key, *val) for key, val in items.items()))

        doc, lock = raw[b"Loom.toml"][1], raw[b"Loom.lock"][1]
        for tree in (update(b"Loom.toml", doc.replace(b"[]", b'["Dma"]')),
                     update(b"Loom.toml", doc.replace(b'data', b'system')),
                     update(b"Loom.lock", lock.replace(b'ad102', b't8132')),
                     update(b"Loom.lock", lock.replace(b'[firmware]', b'[other]')),
                     update(b"firmware/bootloader", b"new content"),
                     update(b"Loom.lock", lock, 3),
                     update(b"extra", b"data"),
                     update(b"firmware/bootloader", self.ada["bootloader"], 5)):
            with self.assertRaises(ValueError):
                load(tree)
        pin = digest(self.ada["bootloader"]).hex().encode()
        changed = update(b"Loom.lock", lock.replace(pin, b"0"*64))
        with self.assertRaises(ValueError):
            load(changed).verify_files(changed)

    def test_source(self):
        handoff = self.src/"handoff.toml"
        for old, new in (("65536", "65537"), ("65536", "131072"),
                         ("0x8132", "0x8103"), ("stream = 1", "stream = 256")):
            text = handoff.read_text()
            handoff.write_text(text.replace(old, new))
            with self.assertRaises(ValueError):
                build(self.src_fd, "t8132", "0.1.0")
            handoff.write_text(text)
        path = self.src/"bootloader"
        path.rename(self.src/"archive")
        path.symlink_to("archive")
        with self.assertRaises(OSError):
            build(self.src_fd, "ad102", "0.1.0")

    def test_no_partial_stage(self):
        data = self.ada["gsp_ga10x.bin"]
        pin = digest(data)
        args = (1, 2, 3, 4096, 8192)
        window = pack("<5Q", *args)
        wrong = [(window, pin[:-1]), (window, pin[:-1]+bytes([pin[-1]^1])), (window[:-8], pin)]
        for i, bad in enumerate((65536, 1048576, 0, (1 << 48)-4096, 4096)):
            wrong.append((pack("<5Q", *args[:i], bad, *args[i+1:]), pin))
        for grant, lock in wrong:
            dst = bytearray([91])*8192
            self.assertEqual(stage(grant, data, lock, dst), 0)
            self.assertEqual(dst, bytes([91])*8192)

    def test_device_identity(self):
        raw = bytes([2])*16384
        image = DESCRIPTOR.pack(b"NFW1", 1, 2, 0x8132, 7, 0x10000, len(raw), digest(raw))
        claim = pack("<4Q", 2, 7, 0x10000, len(raw))
        self.assertEqual(attest(image, claim, raw), len(raw))
        for n in (0, 4, 6, 8, 12, 16, 24, 32, 63):
            wire = image[:n]+bytes([image[n]^1])+image[n+1:]
            self.assertEqual(attest(wire, claim, raw), 0)
        for n in range(4):
            self.assertEqual(attest(image, claim[:n*8], raw), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

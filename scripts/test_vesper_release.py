"""Check release selection, checksum identity and extraction without a network."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import vesper_release as vr


class Waves(unittest.TestCase):
    def setUp(self):
        self.pin = vr.resolve(True)
        self.refs = (f"{self.pin.revision}\trefs/heads/main\n"
                     f"{self.pin.revision}\trefs/tags/{self.pin.tag}\n"
                     f"{'a'*40}\trefs/tags/wave-1\n")

    def test_published_main(self):
        with patch("subprocess.check_output", return_value=self.refs):
            self.assertEqual(vr.resolve(False), self.pin)
        # Reject a stale release, ambiguous current tag and unrelated bootstrap.
        for refs in (self.refs.replace(self.pin.revision, "b"*40, 1),
                     self.refs+f"{self.pin.revision}\trefs/tags/wave-3\n",
                     self.refs.replace(self.pin.tag, "bootstrap-vesper-4")):
            with self.assertRaises(ValueError):
                vr.published(refs)

    def test_new_wave(self):
        commit = "f"*40
        tag = "wave-98765"
        refs = self.refs.replace(self.pin.revision, commit, 1)+f"{commit}\trefs/tags/{tag}\n"
        digest = "e"*64
        spec = vr.Release(commit, tag, digest)

        def download(selected, name, path):
            self.assertEqual((selected, name), (tag, "SHA256SUMS"))
            path.write_text(f"{digest}  {spec.folder}.tar.xz\n")

        with patch("subprocess.check_output", return_value=refs), patch.object(vr, "download", download):
            self.assertEqual(vr.resolve(False), spec)
        for data in ("", "invalid  file", f"{digest}  file2", f"{digest}  file\n"*2):
            with self.assertRaises(ValueError):
                vr.checksum(data, "file")

    def test_install(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        archive = folder/"compiler.tar.xz"

        def write(extra=None):
            with tarfile.open(archive, "w:xz") as tar:
                for name in ["vesper", "vesper-semver"]:
                    item = tarfile.TarInfo(self.pin.folder+"/"+name)
                    sample = b"#!/bin/sh\nexit 0\n"
                    item.size = len(sample)
                    item.mode = 0o755
                    tar.addfile(item, BytesIO(sample))
                if extra:
                    tar.addfile(extra, BytesIO())
            return vr.Release(self.pin.revision, self.pin.tag, sha256(archive.read_bytes()).hexdigest())

        def fetch(tag, filename, path):
            path.write_bytes(archive.read_bytes())

        good = write()
        with self.assertRaisesRegex(ValueError, "checksum"):
            vr.extract(archive, folder, self.pin)
        with patch.object(vr, "download", side_effect=fetch) as download:
            for _ in range(2):
                self.assertTrue(vr.install(good, folder/"cache").is_file())
            self.assertEqual(download.call_count, 1)
        for name in ("../outside", "unexpected/file", "/absolute"):
            bad = write(tarfile.TarInfo(name))
            with self.assertRaisesRegex(ValueError, "unsafe"):
                vr.extract(archive, folder, bad)
        link = tarfile.TarInfo(good.folder+"/link")
        link.type = tarfile.SYMTYPE
        link.linkname = "../outside"
        bad = write(link)
        with self.assertRaisesRegex(ValueError, "unsafe"):
            vr.extract(archive, folder, bad)


if __name__ == "__main__":
    unittest.main(verbosity=2)

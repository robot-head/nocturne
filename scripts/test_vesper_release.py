"""Check release selection, checksum identity and extraction without a network."""
from hashlib import sha256
from io import BytesIO
import json
import os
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
        moved = self.refs.replace(self.pin.revision, "d"*40)
        with patch("subprocess.check_output", return_value=moved), self.assertRaises(ValueError):
            vr.resolve(False, published_parent=True)
        # Reject a stale release, ambiguous current tag and unrelated bootstrap.
        for refs in (self.refs.replace(self.pin.revision, "b"*40, 1),
                     self.refs+f"{self.pin.revision}\trefs/tags/wave-3\n",
                     self.refs.replace(self.pin.tag, "bootstrap-vesper-4")):
            with self.assertRaises(ValueError):
                vr.published(refs)

    def test_archive_hosts(self):
        records = {}
        for system, machine, target in (("Linux", "x86_64", "x86_64-linux"),
                                        ("Darwin", "arm64", "aarch64-macos")):
            with self.subTest(target=target), patch("platform.system", return_value=system), \
                    patch("platform.machine", return_value=machine):
                release = vr.resolve(True)
                self.assertEqual((release.tag, release.revision), (self.pin.tag, self.pin.revision))
                self.assertEqual(release.folder, f"vesper-{release.tag}-{target}")
                records[target] = release
                for other in records.values():
                    if other != release:
                        with self.assertRaisesRegex(ValueError, "conflicts"):
                            vr.read_selection(json.dumps(vars(other)))
        self.assertNotEqual(records["x86_64-linux"].sha256, records["aarch64-macos"].sha256)
        with patch("platform.system", return_value="Darwin"), \
                patch("platform.machine", return_value="x86_64"), self.assertRaises(ValueError):
            vr.resolve(True)

    def test_new_wave(self):
        for system, machine in (("Linux", "x86_64"), ("Darwin", "arm64")):
            with self.subTest(system=system), patch("platform.system", return_value=system), \
                    patch("platform.machine", return_value=machine):
                self.check_new_wave()

    def check_new_wave(self):
        commit = "f"*40
        tag = "wave-98765"
        refs = self.refs.replace(self.pin.revision, commit, 1)+f"{commit}\trefs/tags/{tag}\n"
        digest = "e"*64
        spec = vr.Release(commit, tag, digest)

        def download(selected, name, path):
            self.assertEqual((selected, name), (tag, "SHA256SUMS"))
            # The same manifest carries multiple different host archives.
            other = "aarch64-macos" if vr.host().target == "x86_64-linux" else "x86_64-linux"
            path.write_text(f"{'b'*64}  vesper-{tag}-{other}.tar.xz\n"
                            f"{digest}  {spec.folder}.tar.xz\n")

        with patch("subprocess.check_output", return_value=refs), patch.object(vr, "download", download):
            self.assertEqual(vr.resolve(False), spec)
        for data in ("", "invalid  file", f"{digest}  file2", f"{digest}  file\n"*2):
            with self.assertRaises(ValueError):
                vr.checksum(data, "file")

    def test_pending_waves(self):
        tip, parent = "b"*40, "c"*40
        pending = self.refs.replace(self.pin.revision, tip, 1)
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": tmp+"/summary"}), \
                patch("subprocess.check_output", return_value=pending), \
                patch("vesper_release.ancestors", return_value=[parent, self.pin.revision]) as history:
            with self.assertRaises(ValueError):
                vr.resolve(False)
            history.assert_not_called()
            self.assertEqual(vr.resolve(False, published_parent=True), self.pin)
            history.assert_called_once_with(tip)
            summary = Path(tmp, "summary").read_text()
            self.assertIn(tip, summary)
            self.assertIn(self.pin.revision, summary)
            refs = pending+f"{parent}\trefs/tags/wave-9997\n"
            self.assertEqual(vr.published(refs, pending_pin=self.pin), (parent, "wave-9997"))
            for refs in ("", pending.replace(self.pin.tag, "wave-2"),
                         pending+f"{self.pin.revision}\trefs/tags/wave-9999\n",
                         refs+f"{parent}\trefs/tags/wave-9998\n",
                         pending+f"{tip}\trefs/tags/wave-9997\n{tip}\trefs/tags/wave-9998\n"):
                with self.assertRaises(ValueError):
                    vr.published(refs, pending_pin=self.pin)
            history.return_value = [parent, "a"*40, self.pin.revision]
            with self.assertRaises(ValueError):
                vr.published(pending, pending_pin=self.pin)
            history.return_value = [parent]
            with self.assertRaises(ValueError):
                vr.published(pending, pending_pin=self.pin)

    def test_ci_selection(self):
        data = vars(self.pin)
        with patch("vesper_release.install", return_value="compiler") as install:
            for override in ({"tag": "main"}, {"revision": "f"*40}, {"sha256": "f"*64},
                             {"tag": "wave-300", "extra": ""}, {"tag": None}):
                with patch("sys.argv", ["installer", "--selection", json.dumps(data | override)]), \
                        self.assertRaises(ValueError):
                    vr.main()
            install.assert_not_called()
            with patch("sys.argv", ["installer", "--selection", json.dumps(data)]):
                vr.main()
            self.assertEqual(install.call_args.args[0], self.pin)

    def test_explicit_rebuild(self):
        historical = "a"*40
        with patch("subprocess.check_output", return_value=self.refs), \
                patch.object(vr, "ancestors", return_value=[historical]) as history, \
                patch.object(vr, "download") as download:
            digest = "3"*64
            download.side_effect = lambda tag, _, path: path.write_text(
                f"{digest}  vesper-{tag}-{vr.host().target}.tar.xz\n")
            self.assertEqual(vr.resolve(False, rebuild="wave-1"),
                             vr.Release(historical, "wave-1", digest))
            history.assert_called_once_with(self.pin.revision)
            self.assertEqual(vr.resolve(False, published_parent=True), self.pin)
            self.assertEqual(vr.resolve(False, rebuild=self.pin.tag), self.pin)
            for tag in ("", "main", "wave-99", historical, "wave-1\n", "../wave-1"):
                with self.assertRaises(ValueError):
                    vr.resolve(False, rebuild=tag)
            with self.assertRaises(ValueError):
                vr.published(self.refs+f"{historical}\trefs/tags/wave-2\n", rebuild="wave-1")
            history.return_value = ["c"*40]
            with self.assertRaises(ValueError):
                vr.resolve(False, rebuild="wave-1")
            self.assertEqual(download.call_count, 1)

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

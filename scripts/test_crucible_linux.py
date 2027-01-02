"""Locked Linux projects, workspace transfer constraints and atomic settlement."""
from io import BytesIO
from pathlib import Path
import os
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from aegis_oci import ANNO, project
from aegis_unpack import DIRECTORY, Node
from aegis_vm import END, PROJECT, START, Result, parse
from astral_store import Publisher, Store, initialize
from crucible_linux import Devbox, LOCK, lock
from linux_project import Project, unpack
from oxbow import Volume, format_volume
from prism_vault import Vault
from rv64 import ROOT
from vpkg import write


def row(path, data=None):
    head = struct.pack("<I", len(path))+path
    return head+struct.pack("<I", 0xffffffff if data is None else len(data))+(data or b"")


def ok(raw):
    return Result(0, b"", b"", raw)


class Folders(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        format_volume(folder/"data")
        self.fs = self.enterContext(Volume(folder/"data"))
        self.fs.mkdir("source")
        self.fs.write("source/input", b"initial")
        self.fs.write("other", b"sibling")
        self.base = self.fs.generation
        self.edited = row(b"dir")+row(b"dir/output", b"edited")+row(b"input", b"second")

    def test_commit(self):
        with Project.open(self.fs, "source", commit=True) as p:
            self.assertEqual(set(p.initial), {b"input"})
            self.assertEqual(p.finish(ok(self.edited), commit=True), self.base+1)
        self.assertEqual(self.fs.read("source/input"), b"second")
        self.assertEqual(self.fs.read("source/dir/output"), b"edited")
        self.assertEqual(self.fs.read("other"), b"sibling")
        with Project.open(self.fs, "source", commit=True) as p:
            self.assertEqual(p.finish(ok(self.edited), commit=True), self.base+1)
        with Project.open(self.fs, "source", commit=True, delete=True) as p:
            self.assertEqual(p.finish(ok(b""), commit=True), self.base+2)
        self.assertEqual(self.fs.list("source"), [])

    def test_reject(self):
        with Project.open(self.fs, "source") as p:
            self.assertEqual(p.finish(ok(self.edited)), self.base)
            with self.assertRaises(PermissionError):
                p.finish(ok(self.edited), commit=True)
        with Project.open(self.fs, "source", commit=True) as p:
            self.assertEqual(p.finish(Result(1, b"", b"error"), commit=True), self.base)
            with self.assertRaises(PermissionError):
                p.finish(ok(row(b"unexpected", b"hello")), commit=True)
        with self.assertRaises(ValueError):
            Project.open(self.fs, "/", commit=True)
        self.assertEqual(self.fs.generation, self.base)
        with Project.open(self.fs, "source", commit=True) as p:
            self.fs.write("source/input", b"new head")
            with self.assertRaises(ValueError):
                p.finish(ok(self.edited), commit=True)
        self.assertEqual(self.fs.read("source/input"), b"new head")
        self.assertEqual(self.fs.generation, self.base+1)

    def test_wire(self):
        initial = START+bytes(12)+PROJECT
        head = initial+struct.pack("<I", len(self.edited))
        self.assertEqual(parse(head+self.edited+END), ok(self.edited))
        with self.assertRaises(ValueError):
            parse(head+self.edited[:-1]+END)
        for bad in (row(b"./name"), row(b"../bad"), row(b"bad\0"), row(b"name/./child"),
                    row(b"/absolute"), row(b"nested/file"), row(b"parent", b"x")+row(b"parent/a"),
                    row(b"huge", bytes(32769)), row(b"name")*2, row(b""), self.edited[:-1],
                    b"".join(row(str(i).encode()) for i in range(32))):
            with self.assertRaises(ValueError):
                unpack(bad)


class Lock(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))
        self.manifest = self.path/"flake.lock"
        self.manifest.write_bytes(b"{}")
        self.arch = os.environ.get("AEGIS_ARCH", "rv64")
        busy = Path(os.environ["AEGIS_BUSYBOX"]).read_bytes() if "AEGIS_ARCH" in os.environ else b"data"
        entries = {b"bin": DIRECTORY, b"bin/busybox": Node(0, 0o755, 0, 0, busy)}
        pkg = project(entries, self.arch, "sha256:"+"a"*64, {}, {ANNO+"tier": "2"},
                      "@test/project", "1.0.0")
        key = self.path/"keys"
        key.mkdir(mode=0o700)
        data = BytesIO()
        with Vault(key) as vault:
            vault.run("create", "demo")
            initialize(self.path/"db", [Publisher(vault.run("public", "demo"), 0)], arch=self.arch)
            write(data, pkg, vault, "demo", 0)
        with Store(self.path/"db") as db:
            db.stage(data.getvalue())

    def test_lock(self):
        kernel = self.path/"kernel"
        kernel.write_bytes(b"boot")
        with Store(self.path/"db") as db:
            pinned = lock(db, self.path, kernel, 1)
            file = self.path/LOCK
            file.write_bytes(pinned)
            self.assertEqual(Devbox.open(db, self.path, kernel).kernel, b"boot")
            with patch("crucible_linux.run", side_effect=ValueError("guest fault")) as launch:
                box = Devbox.open(db, self.path, kernel, stage2=True)
                with self.assertRaisesRegex(ValueError, "guest fault"):
                    box.execute(["/bin/busybox", "true"])
                launch.assert_called_once()
                self.assertTrue(launch.call_args.kwargs["stage2"])
                self.assertEqual(launch.call_args.args[1], b"boot")
            kernel.write_bytes(b"replacement")
            with self.assertRaises(ValueError):
                Devbox.open(db, self.path, kernel)
            kernel.write_bytes(b"boot")
            for invalid in (pinned+b'path = "/"\n', pinned.replace(b"false", b"true"),
                            pinned.replace(b"flake.lock", b"../name")):
                file.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    Devbox.open(db, self.path, kernel)
            file.write_bytes(pinned)
            self.manifest.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                Devbox.open(db, self.path, kernel)

    def test_display_grant(self):
        kernel = self.path/"kernel"
        kernel.write_bytes(b"boot")
        file = self.path/LOCK
        with Store(self.path/"db") as db:
            file.write_bytes(lock(db, self.path, kernel, 1))
            with self.assertRaises(ValueError):
                Devbox.open(db, self.path, kernel, wayland=True)
            plain = Devbox.open(db, self.path, kernel)
            with self.assertRaises(ValueError):
                plain.execute(["gui"], present=Mock())
            gui = lock(db, self.path, kernel, 1, wayland=True)
            self.assertIn(b"enable_wayland_gui = true", gui)
            for extra in (b"allow_gpu_compute", b"emulate_4k_granule"):
                file.write_bytes(gui.replace(extra+b" = false", extra+b" = true"))
                with self.assertRaises(ValueError):
                    Devbox.open(db, self.path, kernel, wayland=True)
            file.write_bytes(gui)
            with self.assertRaises(ValueError):
                Devbox.open(db, self.path, kernel)
            box = Devbox.open(db, self.path, kernel, wayland=True)
            from wayland_bridge import Surface
            frame = Surface(7, 1, 1, 0xf4ac51, bytes(4))
            good = Result(0, b"", b"", b"", frame)
            project, present = Mock(), Mock()
            with patch("crucible_linux.run", return_value=good) as launch:
                present.side_effect = FileExistsError
                with self.assertRaises(FileExistsError):
                    box.execute(["gui"], project=project, commit=True, present=present)
                self.assertTrue(launch.call_args.kwargs["wayland"])
                project.finish.assert_not_called()
                present.assert_called_once_with(frame)
                present.side_effect = None
                box.execute(["gui"], project=project, commit=True, present=present)
                project.finish.assert_called_once_with(good, commit=True)
                launch.return_value = Result(1, b"", b"failure")
                present.reset_mock()
                self.assertEqual(box.execute(["gui"], present=present).status, 1)
                present.assert_not_called()

    @unittest.skipUnless("AEGIS_ARCH" in os.environ, "set AEGIS_ARCH, AEGIS_KERNEL and AEGIS_BUSYBOX")
    def test_execution(self):
        self.run_execution(False)

    @unittest.skipUnless("AEGIS_ARCH" in os.environ and
                         (os.environ["AEGIS_ARCH"] != "x86_64" or os.environ.get("BOCHS")),
                         "set the Linux fixture and, on x86, BOCHS")
    def test_stage2(self):
        self.run_execution(True)

    def run_execution(self, stage2):
        options = ["--store", self.path/"db", "--kernel", os.environ["AEGIS_KERNEL"], self.path]
        cli = ROOT/"bin/crucible"
        data = subprocess.check_output([cli, "lock", "--linux", *options, "--image", "1"])
        (self.path/LOCK).write_bytes(data)
        volume = self.path/"volume"
        format_volume(volume)
        with Volume(volume) as fs:
            fs.mkdir("src")
            fs.write("src/input", b"original\n")
            fs.write("sibling", b"private")
            base = fs.generation
        options.extend(["--volume", volume, "--cwd", "src", "--commit"])
        if stage2:
            options.append("--stage2")
        script = """set -e
test ! -e ../sibling
/bin/busybox cat input
echo next >input
/bin/busybox mkdir dir
echo result >dir/output
pwd"""
        out = subprocess.check_output([cli, "dev", "--linux", *options, "--",
                                       "/bin/busybox", "sh", "-c", script])
        self.assertEqual(out, b"original\n/workspace\n")
        mixed = subprocess.check_output([
            ROOT/"bin/vesh", "--devbox", self.path, self.path/"db", os.environ["AEGIS_KERNEL"],
            *(["--devbox-stage2"] if stage2 else []),
            "--machine", "-c", 'vscan WARN |~> crucible exec -- /bin/busybox cat |>> vrel --count'],
            input=b"WARN one\nok\nWARN two\n")
        self.assertEqual(mixed, b'{"count":2}\n')
        with Volume(volume) as fs:
            self.assertEqual(fs.generation, base+1)
            self.assertEqual(fs.read("src/input"), b"next\n")
            self.assertEqual(fs.read("src/dir/output"), b"result\n")
            self.assertEqual(fs.read("sibling"), b"private")


if __name__ == "__main__":
    unittest.main()

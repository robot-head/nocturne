"""The QEMU guest sees only a descriptor for one locked regular image."""
import fcntl
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from guest_disk import attach


class Disk(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.root/"image,file=unrelated.raw"
        self.path.write_bytes(b"a"*(11*4096))

    def test_identity_and_lock(self):
        with attach(self.path) as (args, (fd,)):
            self.assertNotIn(str(self.path), " ".join(args))
            self.assertIn("read-only=on", " ".join(args))
            self.assertEqual(fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE, os.O_RDONLY)
            with self.assertRaises(BlockingIOError), attach(self.path, writable=True):
                self.fail()
            old = self.path.rename(self.root/"moved")
            self.path.write_bytes(bytes(12*4096))
            self.assertEqual(os.pread(fd, 1, 0), b"a")
            self.assertTrue(os.path.samefile(old, fd))
        with self.assertRaises(OSError):
            os.fstat(fd)
        with attach(old, writable=True) as (args, (fd,)):
            self.assertIn("read-only=off", " ".join(args))
            self.assertEqual(fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE, os.O_RDWR)

    def test_explicit_permission(self):
        tool = Path(__file__).resolve().parents[1]/"bin/nocturne"
        for args in (["run", "--archive", "unknown.zip"],
                     ["build", "--keyboard"],
                     ["run", "--keyboard"],
                     ["run", "--capture", "screen.png", "--keyboard"],
                     ["run", "--display", "--keyboard", "--store", self.root],
                     ["run", "--display", "--capture", "screen.png"],
                     ["run", "--capture", "screen.txt"],
                     ["test", "--capture", "screen.png"],
                     ["build", "--capture", "screen.png"],
                     ["run", "--display", "--store", self.root/"missing"],
                     ["run", "--capture", "screen.png", "--store", self.root/"missing"],
                     ["test", "--store", self.root],
                     ["build", "--archive", "not-a-zip"],
                     ["run", "riscv64", "--write-volume"],
                     ["run", "--volume", self.path, "--write-v"],
                     ["build", "aarch64", "--volume", self.path, "--write-volume"],
                     ["test", "x86_64", "--volume", self.path],
                     ["build", "riscv64", "--volume", self.path],
                     ["test", "--volume", self.path]):
            with self.subTest(args=args):
                result = subprocess.run([tool, *args], stdin=subprocess.DEVNULL, timeout=10,
                                        capture_output=True)
                self.assertEqual(result.returncode, 2, result.stderr[-200:])
                self.assertIn(b"usage:", result.stderr)
        self.assertEqual(self.path.read_bytes(), b"a"*(11*4096))

    def test_transport(self):
        for arch in ("riscv64", "aarch64", "x86_64"):
            with attach(self.path, arch=arch) as (args, fds):
                self.assertEqual(len(fds), 1)
                self.assertIn("read-only=on", " ".join(args))
                self.assertEqual("addr=05.0" in args[-1], arch == "x86_64")
                self.assertEqual("virtio-mmio-bus.0" in args[-1], arch != "x86_64")
        with self.assertRaises(ValueError), attach(self.path, arch="unknown"):
            self.fail()

    def test_extent(self):
        for count in (0, 10*4096, 11*4096+1, 4097*4096):
            os.truncate(self.path, count)
            with self.assertRaises(ValueError), attach(self.path):
                self.fail()
        os.truncate(self.path, 4096*4096)
        with attach(self.path) as (_, (fd,)):
            self.assertEqual(os.fstat(fd).st_size, 4096*4096)

    def test_special_files(self):
        link = self.root/"latest"
        link.symlink_to(self.path)
        pipe = self.root/"pipe"
        os.mkfifo(pipe)
        for path in (self.root, link, pipe):
            with self.assertRaises((ValueError, OSError)), attach(path):
                self.fail()


if __name__ == "__main__":
    unittest.main(verbosity=2)

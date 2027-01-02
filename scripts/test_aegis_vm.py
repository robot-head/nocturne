"""Linux guest integration uses local kernel/BusyBox pairs, never a download."""
from io import BytesIO
import json
import os
from pathlib import Path
import struct
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from aegis_image import Image
from aegis_oci import ARCH, Unpacker, build
from aegis_vm import END, MAX_IO, START, TARGET, Result, capture, command, initrd, parse
from astral_store import Publisher, Store, initialize
from prism_vault import Vault
from rv64 import ROOT
from test_aegis_oci import layout, tar
from vpkg import write


def fixture(base, guest, arch, executable, *, tier=2, user="0", extra=()):
    tree = tar([("bin/busybox", executable, 0o6755),
                ("bin/sh", (tarfile.SYMTYPE, "busybox"), 0o777),
                ("etc/passwd", b"guest:x:1234:100:Test:/:/bin/sh\n", 0o644),
                ("etc/group", b"team:x:456:\n", 0o644), *extra])
    machine = next(k for k, v in ARCH.items() if v == arch)
    layout(base/"oci", [("+zstd", tree)], arch=machine, tier=tier, user=user)
    pkg = build(base/"oci", arch, "nightly", "@demo/busybox", "0.1.0", guest)
    keys = base/"keys"
    keys.mkdir(mode=0o700)
    out = BytesIO()
    with Vault(keys) as vault:
        vault.run("create", "demo")
        initialize(base/"store", [Publisher(vault.run("public", "demo"), 0)], arch=arch)
        write(out, pkg, vault, "demo", 0)
    with Store(base/"store") as store:
        return store.stage(out.getvalue())[0].manifest.root


class Linux(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guest = cls.enterClassContext(Unpacker())

    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory()))
        self.raw = bytes(range(256))*36

    def image(self, **kw):
        root = fixture(self.base, self.guest, "x86_64", self.raw, **kw)
        self.db = self.enterContext(Store(self.base/"store"))
        return Image(self.db, root.hex())

    def test_pin(self):
        img = self.image(user="guest:team")
        self.assertEqual(img.identity(), (1234, 456))
        self.assertEqual(img.read("bin/busybox", 4090, 18), self.raw[4090:4108])
        self.assertEqual(img.read("bin/busybox", len(self.raw), 9), b"")
        for key in ("bin", "bin/sh", "../a", "missing", "/bin/sh"):
            with self.assertRaises(ValueError):
                img.read(key, 0, 2)
        control = img.control(["-c", "a $b"], entry="sh")
        self.assertEqual(control[20:], b"/\0/bin/sh\0sh\0-c\0a $b\0PATH=/bin\0")
        self.assertEqual(struct.unpack_from("<5I", control), (1234, 456, 3, 1, 1))
        gui = img.control([], wayland=True)
        self.assertIn(b"WAYLAND_SOCKET=3\0XDG_RUNTIME_DIR=/tmp\0", gui)
        self.assertIn(b"bridge\0", initrd(img, b"INIT", gui, b"", wayland=True))
        self.assertNotIn(b"WAYLAND_SOCKET", control)
        self.assertNotIn(b"$b", img.control([]))
        one = initrd(img, b"INIT", control, b"INPUT")
        self.assertIn(b"rootfs/bin/sh\0", one)
        self.assertEqual(len(one) % 512, 0)
        self.assertEqual(one, initrd(img, b"INIT", control, b"INPUT"))
        for kwargs in (dict(memory=128), dict(fuel=999), dict(tiers=1)):
            with self.assertRaises(ValueError):
                Image(self.db, 1, **kwargs)
        with patch.object(self.db, "arch", "rv64"), self.assertRaises(ValueError):
            Image(self.db, 1)
        for words in (["bad\0"], ["z"*4096], ["f"]*1025, ["a"*1024]*80):
            with self.assertRaises(ValueError):
                img.control(words)

    def test_tier(self):
        img = self.image(tier=1)
        self.assertEqual(img.identity(), (65534, 65534))
        with self.assertRaises(ValueError):
            initrd(img, b"I", img.control([]), b"")
        with self.assertRaises(ValueError):
            Image(self.db, 1, tiers=2)

    def test_mount(self):
        img = self.image(extra=(("tmp", (tarfile.SYMTYPE, "/"), 0o777),))
        with self.assertRaises(ValueError):
            initrd(img, b"I", img.control([]), b"")

    def test_separate_bridge(self):
        img = self.image(user="65533")
        self.assertEqual(img.identity()[0], 65533)
        self.assertNotIn(b"WAYLAND_SOCKET", img.control([]))
        with self.assertRaisesRegex(ValueError, "reserved Wayland identity"):
            img.control([], wayland=True)

    def test_transport(self):
        payload = START+END+b"\x1b\x00"
        header = START + struct.pack("<3I", 7 << 8, len(payload), 3)
        self.assertEqual(parse(b"firmware"+header+payload+b"err"+END+b"power"),
                         Result(7, payload, b"err"))
        self.assertEqual(parse(START+struct.pack("<3I", 9, 0, 0)+END).status, 137)
        for invalid in (b"", header, header+payload+END,
                        START+struct.pack("<3I", 0, MAX_IO+1, 0)+END):
            with self.assertRaises(ValueError):
                parse(invalid)
        with self.assertRaises(TimeoutError):
            capture(["sleep", "5"], 0.05)
        for arch in TARGET:
            cmd = command(arch, 256, "kernel", "rd")
            self.assertEqual(cmd[cmd.index("-nic")+1], "none")
            self.assertTrue({"-nodefaults", "-no-user-config", "tcg"} <= set(cmd))
            self.assertFalse({"-drive", "-virtfs", "-fsdev", "-netdev"} & set(cmd))

    def test_linux(self):
        arch = os.environ.get("AEGIS_ARCH")
        if not arch:
            self.skipTest("set AEGIS_ARCH, AEGIS_BUSYBOX and AEGIS_KERNEL for Linux boot")
        busy = Path(os.environ["AEGIS_BUSYBOX"]).read_bytes()
        kernel = Path(os.environ["AEGIS_KERNEL"])
        root = fixture(self.base, self.guest, arch, busy)
        cmd = [ROOT/"bin/aegis"]
        args = ["--store", self.base/"store", root.hex()]
        info = json.loads(subprocess.check_output([*cmd, "inspect", *args]))
        self.assertEqual(info["arch"], arch)
        self.assertEqual(subprocess.check_output([*cmd, "read", *args, "bin/busybox",
                                                  "--offset", "4094", "--size", "32"]), busy[4094:4126])
        script = """set -e
b=/bin/busybox
$b uname -m
$b id -u
$b id -g
test ! -u "$b" && test ! -g "$b"
test ! -e /control
test ! -e /dev/console
echo hello >/tmp/test
$b cat /tmp/test
echo readonly >/ro && exit 89
echo done >/dev/null
$b cat
exit 7"""
        payload = START+b"\0\1"+END
        modes = [[]]
        if arch != "x86_64" or os.environ.get("BOCHS"):
            modes.append(["--stage2"])
        for options in modes:
            with self.subTest(options=options):
                r = subprocess.run([*cmd, "run", *args, "--kernel", kernel, "--stdin",
                                    "--timeout", "300", *options, "--", "sh", "-c", script],
                                   input=payload, capture_output=True)
                self.assertEqual(r.returncode, 7, r.stderr)
                self.assertIn(b"Read-only file system", r.stderr)
                self.assertEqual(r.stdout, TARGET[arch][0].encode()+b"\n65534\n65534\nhello\n"+payload)


if __name__ == "__main__":
    unittest.main()

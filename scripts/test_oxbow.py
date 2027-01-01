"""Exercise the actual Vesper ABI, foreground durability and checkpoint failure cuts."""
import errno
import os
from pathlib import Path
import shutil
import struct
import tempfile
import threading
import unittest

from oxbow import BLOCK, DATA, DIR, EXEC, MAX_FILE, READ, RING, Volume, engine, format_volume


class VolumeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core = engine()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.image = Path(self.temp.name) / "disk"
        format_volume(self.image, volume=37, blocks=80, core=self.core)

    def mount(self, path=None, **kwargs):
        return Volume(path or self.image, core=self.core, **kwargs)

    def test_paths_and_authority(self):
        with self.mount() as fs:
            with self.assertRaises(BlockingIOError):
                self.mount()
            with self.assertRaises(FileExistsError):
                format_volume(self.image, core=self.core)
            for path in ("a//b", "/.", "../etc", b"x\0y", "x"*41):
                with self.assertRaises(ValueError):
                    fs.write(path, b"bad")
            fs.mkdir("docs")
            fs.mkdir("docs/sub")
            fs.write("docs/sub/café", b"text")
            inode = fs.stat("docs/sub/café").inode
            before = fs.generation
            with self.assertRaises(ValueError):
                fs.rename("docs", "docs/sub/loop")
            with self.assertRaisesRegex(OSError, "not empty"):
                fs.remove("docs")
            with self.assertRaises(FileExistsError):
                fs.rename("docs/sub/café", "docs/sub")
            self.assertEqual(fs.generation, before)
            fs.rename("docs/sub/café", "/readme")
            self.assertEqual(fs.stat("readme").inode, inode)
            self.assertEqual(fs.read("readme"), b"text")
            fs.remove("docs/sub")
            fs.mkdir("docs/locked", READ | EXEC)
            fs.write("script", b"executable", EXEC)
            with self.assertRaises(PermissionError):
                fs.read("script")
            with self.assertRaises(PermissionError):
                fs.write("script", b"changed")
            with self.assertRaises(PermissionError):
                fs.write("docs/locked/leaf", b"denied")
            self.assertTrue(fs.stat("docs").mode & DIR)
            self.assertEqual([e.name for e in fs.list("/")], [b"docs", b"readme", b"script"])
        with self.assertRaises(OSError):
            self.mount(volume=38)
        with self.mount(volume=37) as fs:
            self.assertEqual(fs.read("readme"), b"text")

    def test_cow_and_capacity(self):
        with self.mount() as fs:
            fs.write("file", b"a"*MAX_FILE)
            entries = fs.stat("file").pages
            replacement = b"a"*(MAX_FILE-1) + b"b"
            fs.write("file", replacement)
            self.assertEqual(entries[:-1], fs.stat("file").pages[:-1])
            self.assertNotEqual(entries[-1][0], fs.stat("file").pages[-1][0])
            self.assertEqual(fs.read("file"), replacement)
            with self.assertRaises(OSError) as ctx:
                fs.write("file", replacement+b"x")
            self.assertEqual(ctx.exception.errno, errno.EFBIG)
            self.assertEqual(fs.read("file"), replacement)
        short = self.image.with_suffix(".small")
        format_volume(short, blocks=DATA+1, core=self.core)
        with self.mount(short) as fs:
            fs.write("file", b"one")
            with self.assertRaises(OSError) as ctx:
                fs.write("file", b"two")
            self.assertEqual(ctx.exception.errno, errno.ENOSPC)
            self.assertEqual(fs.read("file"), b"one")

    def test_clone_blocks_and_recovery(self):
        tiny = self.image.with_name("tiny")
        format_volume(tiny, core=self.core, blocks=DATA+3)
        blob = b"a"*BLOCK + b"b"
        with self.mount(tiny) as fs:
            fs.write("src", blob)
            fs.reflink("src", "dst")
            self.assertNotEqual(fs.stat("src").inode, fs.stat("dst").inode)
            self.assertEqual(fs.stat("src").pages, fs.stat("dst").pages)
            fs.write("dst", blob[:-1]+b"z")
            self.assertEqual(fs.stat("src").pages[0], fs.stat("dst").pages[0])
            self.assertNotEqual(fs.stat("src").pages[1], fs.stat("dst").pages[1])
            fs.reflink("dst", "third")
            self.assertEqual(len(fs._current.blocks), 3)
            fs.checkpoint()
        with self.mount(tiny) as fs:
            self.assertEqual(fs.read("src"), blob)
            self.assertEqual(fs.read("dst"), blob[:-1]+b"z")
            fs.remove("dst")
            fs.write("src", b"")
            self.assertEqual(fs.read("third"), blob[:-1]+b"z")
            fs.checkpoint()
        with self.mount(tiny) as fs:
            self.assertEqual(fs.read("third"), blob[:-1]+b"z")

    def test_clone_grants_and_wire_rules(self):
        with self.mount() as fs:
            fs.write("a", b"A")
            fs.write("b", b"B")
            fs.write("readonly", b"R", mode=READ)
            fs.write("unreadable", b"R", mode=EXEC)
            fs.mkdir("dir")
            fs.reflink("a", "copy")
            inode = fs.stat("b").inode
            fs.reflink("a", "b", replace=True)
            self.assertEqual(fs.stat("b").inode, inode)
            self.assertEqual(fs.read("b"), b"A")
            generation = fs.generation
            for src, dst, replace in (("a", "a", True), ("a", "b", False),
                                      ("a", "readonly", True), ("unreadable", "c", False),
                                      ("dir", "c", True), ("a", "dir", True)):
                with self.assertRaises(OSError):
                    fs.reflink(src, dst, replace=replace)
            self.assertEqual(generation, fs.generation)
            # Even when sharing is present, a raw put cannot invent aliases.
            draft = bytearray(fs._current.data)
            refs = struct.pack("<II", *fs.stat("a").pages[0])
            self.assertEqual(self.core.call("put", draft, 1, b"forged", 3, 1, refs), 0)
            self.assertEqual(draft, fs._current.data)
            # Duplicate blocks need both the feature bit and identical CRCs.
            for index in (56, 128*2+68):
                damaged = bytearray(draft)
                damaged[index] ^= 1
                damaged[124:128] = bytes(4)
                struct.pack_into("<I", damaged, 124, self.core.call("checksum", bytes(damaged)))
                self.assertEqual(self.core.call("validate", bytes(damaged), fs.volume, fs.blocks), 0)

    def test_checkpoint_reclamation_under_pressure(self):
        tiny = self.image.with_suffix(".tiny")
        format_volume(tiny, blocks=DATA+2, core=self.core)
        with self.mount(tiny, background=False) as fs:
            for i in range(20):
                fs.write("file", bytes([i]))
            self.assertGreater(fs.checkpoint_generation, 15)
        with self.mount(tiny) as fs:
            self.assertEqual(fs.read("file"), bytes([19]))

    def test_wraps_without_checkpoint_worker(self):
        for turn in range(3):
            with self.mount(background=False) as fs:
                for i in range(3*RING+1):
                    current = struct.pack("<QQ", turn, i) * 300
                    fs.write("note", current)
                    self.assertEqual(fs.read("note"), current)
                    self.assertLessEqual(fs.generation - fs.checkpoint_generation, RING)
            with self.mount() as fs:
                self.assertEqual(fs.read("note"), current)
        self.assertGreater(fs.checkpoint_generation, 60)

    def test_concurrent_checkpoint_freezes_older_root(self):
        start = threading.Event()
        release = threading.Event()

        def pause(phase, slot, data):
            if phase == "snapshot":
                start.set()
                if not release.wait(20):
                    raise TimeoutError("foreground stopped")

        with self.mount(observe=pause) as fs:
            try:
                for i in range(4):
                    fs.write("file", bytes([i]))
                self.assertTrue(start.wait(10))
                self.assertEqual(fs.generation, 5)
                # A paused checkpoint must not hold the foreground lock.
                fs.write("file", b"later")
                self.assertEqual(fs.read("file"), b"later")
                self.assertEqual(fs.checkpoint_generation, 1)
            finally:
                release.set()
        with self.mount() as fs:
            self.assertEqual(fs.checkpoint_generation, 5)
            self.assertEqual(fs.generation, 6)
            self.assertEqual(fs.read("file"), b"later")

    def test_process_stops(self):
        with self.mount(background=False) as fs:
            fs.write("file", b"prior")
            fs.checkpoint()
        for phase in ("data", "data-sync", "commit", "commit-sync", "snapshot", "snapshot-sync"):
            disk = self.image.with_suffix("."+phase)
            shutil.copyfile(self.image, disk)
            pid = os.fork()
            if pid == 0:
                def stop(point, lba, raw):
                    if point == phase:
                        os._exit(77)
                try:
                    with self.mount(disk, background=False, observe=stop) as child:
                        child.write("file", b"next"*1500)
                        child.checkpoint()
                finally:
                    os._exit(98)
            _, status = os.waitpid(pid, 0)
            self.assertEqual(os.waitstatus_to_exitcode(status), 77, phase)
            with self.mount(disk) as recovered:
                expected = b"prior" if phase in ("data", "data-sync", "commit") else b"next"*1500
                self.assertEqual(recovered.read("file"), expected, phase)

    def test_sector_cuts(self):
        old, new = b"a"*8000, b"b"*8000
        with self.mount(background=False) as fs:
            fs.write("file", old)
            fs.checkpoint()
        durable = self.image.read_bytes()
        writes = []
        with self.mount(background=False, observe=lambda *entry: writes.append(entry)) as fs:
            fs.write("file", new)
            fs.checkpoint()
        self.assertEqual([p for p, _, _ in writes],
                         ["data", "data", "data-sync", "commit", "commit-sync", "snapshot", "snapshot-sync"])
        disk = self.image.with_suffix(".cut")
        state = bytearray(durable)
        for phase, lba, raw in writes:
            if raw is None:
                continue
            offset = lba * BLOCK
            for end in (0, 1, 8, 23, 64, 125, 192, *range(512, BLOCK+1, 512)):
                cut = state.copy()
                cut[offset:offset+end] = raw[:end]
                disk.write_bytes(cut)
                with self.mount(disk) as recovered:
                    actual = recovered.read("file")
                    self.assertIn(actual, (old, new), (phase, end))
                    if phase == "data" or phase == "commit" and end < 192:
                        self.assertEqual(actual, old)
                    if phase == "snapshot":
                        self.assertEqual(actual, new)
            state[offset:offset+BLOCK] = raw

    def test_log_gap_and_reused_generation(self):
        with self.mount(background=False) as fs:
            fs.write("a", b"A")
            fs.write("b", b"B")
            fs.write("c", b"C")
        with self.image.open("r+b") as disk:
            disk.seek(3*BLOCK)
            disk.write(bytes(BLOCK))
        with self.mount(background=False) as fs:
            self.assertEqual(fs.generation, 2)
            self.assertEqual(fs.read("a"), b"A")
            fs.write("b", b"B")
        with self.mount() as fs:
            self.assertEqual(fs.generation, 3)
            with self.assertRaises(FileNotFoundError):
                fs.read("c")

    def test_invalid_checkpoint_cannot_return_when_data_restored(self):
        with self.mount(background=False) as fs:
            fs.write("a", b"A")
            fs.write("b", b"B")
            page = fs.stat("b").pages[0][0]
            fs.mkdir("ghost")
            fs.checkpoint()
        with self.image.open("r+b") as disk:
            disk.seek(page*BLOCK)
            disk.write(b"x")
        with self.mount(background=False) as fs:
            self.assertEqual(fs.generation, 2)
            fs.write("b", b"B")
            self.assertEqual(fs.stat("b").pages[0][0], page)
        with self.mount() as fs:
            self.assertEqual(fs.generation, 3)
            self.assertEqual([e.name for e in fs.list()], [b"a", b"b"])

    def test_data_damage_and_wrong_identity(self):
        with self.mount(background=False) as fs:
            fs.write("file", b"prior")
            fs.checkpoint()
            fs.write("file", b"new")
            lba = fs.stat("file").pages[0][0]
        with self.image.open("r+b") as disk:
            disk.seek(lba * BLOCK)
            disk.write(b"x")
        with self.mount() as fs:
            self.assertEqual(fs.read("file"), b"prior")
        with self.image.open("r+b") as disk:
            disk.write(bytes(2*BLOCK))
        with self.assertRaises(OSError):
            self.mount()

    def test_io_error_poison(self):
        def fail(phase, lba, data):
            if phase == "commit":
                raise OSError(errno.EIO, "simulated write failure")
        with self.mount(observe=fail) as fs:
            with self.assertRaises(OSError):
                fs.write("file", b"x")
            with self.assertRaisesRegex(OSError, "reopen"):
                fs.write("retry", b"x")
        with self.mount() as fs:
            self.assertEqual(fs.list(), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)

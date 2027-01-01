"""Oxbow immutable shard durability, demand reads and physical corruption."""
import os
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest

from astral_shards import Shards, PAGE, ROWS, page_record
from oxbow import Volume


class Extents(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.shards = Shards(self.directory)

    def test_restart(self):
        write = self.shards.batch()
        data = random.Random(42).randbytes(PAGE*(ROWS+1)+1)
        pointer = write.blob(data)
        write.flush()
        before = sorted(self.directory.iterdir())
        self.assertEqual(len(before), 2)
        # These are independently mountable Oxbow v1 volumes.
        for path in before:
            with Volume(path, background=False) as volume:
                self.assertEqual(volume.generation, 2)
                self.assertEqual(volume.checkpoint_generation, 2)
                self.assertTrue(volume.read("index"))
        fresh = Shards(self.directory)
        self.assertEqual(fresh.pages, 0)
        self.assertEqual(fresh.blob(pointer), data)
        self.assertLess(fresh.reads, 10)
        duplicate = fresh.batch()
        self.assertEqual(duplicate.blob(data), pointer)
        duplicate.flush()
        self.assertEqual(sorted(self.directory.iterdir()), before)
        with self.assertRaises(ValueError):
            fresh.blob(pointer[:-1])

    def test_zero_and_short(self):
        blob = bytes(PAGE*256+1)
        write = self.shards.batch()
        with self.assertRaises(ValueError):
            write.blob(b"")
        with self.assertRaises(ValueError):
            write.put(b"short")
        pointer = write.blob(blob)
        write.flush()
        self.assertLess(len(self.shards.locations), 8)
        self.assertEqual(self.shards.blob(pointer), blob)

    def test_collect(self):
        write = self.shards.batch()
        raw = [page_record(bytes([i])*PAGE) for i in range(31)]
        keys = list(map(write.put, raw))
        write.flush()
        fresh = Shards(self.directory)
        self.assertEqual(fresh.collect([*reversed(keys), keys[8]]), dict(zip(keys, raw, strict=True)))
        self.assertEqual((fresh.reads, fresh.pages), (1, len(keys)))
        loc = fresh.locations[keys[17]]
        with loc.path.open("r+b") as changed:
            changed.seek(PAGE*loc.lba+1)
            byte = changed.read(1)
            changed.seek(-1, os.SEEK_CUR)
            changed.write(bytes([byte[0] ^ 1]))
        restart = Shards(self.directory)
        self.assertEqual(restart.pages, 0)
        self.assertEqual(restart.read(keys[16]), raw[16])
        with self.assertRaises(ValueError):
            restart.collect(keys[16:19])

    def test_catalogue(self):
        write = self.shards.batch()
        value = write.put(page_record(b"first"))
        write.flush()
        path = self.shards.locations[value].path
        with Volume(path, background=False) as volume:
            lba = volume.stat("index").pages[0][0]
        with path.open("r+b") as file:
            file.seek(lba*PAGE)
            file.write(bytes(32))
        with self.assertRaises(ValueError):
            Shards(self.directory)


if __name__ == "__main__":
    unittest.main(verbosity=2)

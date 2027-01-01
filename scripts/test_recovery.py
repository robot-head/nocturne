"""Compare the streaming recovery machine with an independent Oxbow mount."""
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest

from oxbow import BLOCK, DATA, MAX_FILE, Volume, engine, format_volume
from oxbow_recovery import SUMMARY, engine as inspector, recover, verify


class RecoveryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core = engine()

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.disk = self.root/"volume"
        format_volume(self.disk, volume=91, blocks=80, core=self.core)

    def mount(self, volume=None):
        return Volume(self.disk, background=False, volume=volume, core=self.core)

    def compare(self, expected=None):
        before = self.disk.read_bytes()
        try:
            mount = self.mount(expected)
        except OSError:
            with self.assertRaises(ValueError):
                verify(self.disk, expected)
            return None
        with mount as fs:
            pinned = fs._retained()
            free = next((n for n in range(DATA, fs.blocks) if n not in pinned), 0)
            summary = (fs.volume, fs.blocks, fs.generation, fs.checkpoint_generation,
                       fs._checkpoint, set(fs._orphans), free)
            root = fs._current.data
        report = verify(self.disk, expected)
        self.assertEqual(report.root, root)
        self.assertEqual((report.volume, report.blocks, report.generation, report.checkpoint,
                          report.primary, set(report.info()["retire_slots"]), report.free), summary)
        self.assertEqual(self.disk.read_bytes(), before)
        return report

    def test_boundaries(self):
        self.assertEqual(self.compare().requests, 10)
        self.assertIsNone(self.compare(92))
        with self.mount(), self.assertRaises(BlockingIOError):
            verify(self.disk)
        self.disk.chmod(0o400)
        self.assertEqual(verify(self.disk, 91).generation, 1)
        with self.assertRaises(OSError):
            link = self.root/"alias"
            link.symlink_to(self.disk)
            verify(link)
        with self.assertRaises(ValueError):
            recover(b"a"*65535)
        with self.assertRaises(ValueError):
            verify(self.disk, 0)
        for size in (BLOCK, BLOCK+SUMMARY.size-1, BLOCK+SUMMARY.size+1):
            report = bytearray([17])*size
            self.assertEqual(inspector().call("recover", self.disk.read_bytes(), 0, report), 0)
            self.assertEqual(report, bytes([17])*size)

    def test_checkpoints(self):
        a = self.disk.read_bytes()
        other = self.root/"other"
        format_volume(other, volume=76, blocks=80, core=self.core)
        self.disk.write_bytes(a[:BLOCK]+other.read_bytes()[BLOCK:])
        self.assertIsNone(self.compare())
        self.assertEqual(self.compare(91).primary, 0)
        self.assertEqual(self.compare(76).primary, 1)
        self.disk.write_bytes(bytes(BLOCK*80))
        self.assertIsNone(self.compare())
        # Two independently sealed roots at the same generation and ID.
        peers = []
        for name in ("east", "west"):
            self.disk.write_bytes(a)
            with self.mount() as fs:
                fs.mkdir(name)
                peers.append(fs._current.data)
        self.disk.write_bytes(b"".join(peers)+bytes(BLOCK*78))
        self.assertIsNone(self.compare())

    def test_gap_and_data_damage(self):
        with self.mount() as fs:
            fs.write("one", b"a"*4097)
            fs.write("two", b"b")
            fs.reflink("one", "three")
            fs.remove("one")
        original = self.disk.read_bytes()
        self.assertEqual(self.compare().generation, 5)
        for block, generation in ((0, 5), (1, 5), (2, 1), (3, 2), (4, 3), (5, 4),
                                  (10, 1), (11, 1), (12, 2)):
            data = bytearray(original)
            data[block*BLOCK+BLOCK-1] ^= 1
            self.disk.write_bytes(data)
            with self.subTest(block=block):
                result = self.compare()
                self.assertEqual(result.generation, generation)
                if block == 11:
                    self.assertEqual(result.retire, 0b111100)
                    self.assertEqual(result.free, 10)

    def test_full_volume_and_bitmap_boundary(self):
        # Occupy pages 10 through 79, including a transition between words
        # of the retention bitmap. Both checkpoint copies keep them pinned.
        with self.mount() as fs:
            for n in range(8):
                fs.write(str(n), bytes([n])*MAX_FILE)
            fs.write("last", b"x"*(6*BLOCK))
            fs.checkpoint()
        self.assertEqual(self.compare().free, 0)
        with self.mount() as fs:
            fs.remove("last")
            fs.checkpoint()
        self.assertEqual(self.compare().free, 0)
        with self.mount() as fs:
            fs._reclaim()
        self.assertEqual(self.compare().free, 74)

    def test_wrap(self):
        rng = random.Random(2401)
        with self.mount() as fs:
            fs.mkdir("lib")
            fs.write("lib/code", bytes(range(256))*128)
            fs.reflink("lib/code", "code")
        images = []
        for i in range(30):
            with self.mount() as fs:
                fs.write("lib/change", rng.randbytes(rng.choice((0, 1, 4096, 4097, MAX_FILE))))
                if i % 7 == 4:
                    fs.checkpoint()
            images.append(self.disk.read_bytes())
            self.assertEqual(self.compare().generation, i+5)
        for _ in range(40):
            data = bytearray(rng.choice(images))
            for _ in range(rng.randint(1, 4)):
                block = rng.randrange(30)
                data[block*BLOCK+rng.randrange(BLOCK)] ^= 1 << rng.randrange(8)
            self.disk.write_bytes(data)
            self.compare()


if __name__ == "__main__":
    unittest.main(verbosity=2)

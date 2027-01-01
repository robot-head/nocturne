from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
import random
import subprocess
from tempfile import TemporaryDirectory
import unittest

from astral_pager import PAGE, REQUEST, Pager, worker
from astral_store import Publisher, Store, initialize
from castore_hash import digest
from graft_service import Tenant, select
from prism_vault import Vault
from test_astral_manifest import tree
from vpkg import write


class Paging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(cls.enterClassContext(TemporaryDirectory()))
        with Vault(cls.root) as vault:
            vault.run("create", "a")
            public = vault.run("public", "a")
            initialize(cls.root/"store", [Publisher(public, 0)])
            cls.db = cls.enterClassContext(Store(cls.root/"store"))
            startup = list(reversed(range(11)))
            rng = random.Random(4096)
            cls.data = b"".join(bytes([i])*PAGE if i % 2 else rng.randbytes(PAGE)
                                for i in range(17))+b"tail"
            config = f'entry = "blob"\nstartup = {startup}'
            lock = f'[files]\nblob = "{digest(cls.data).hex()}"'
            archive = tree("pages", kind="wasm", config=config, lock=lock,
                           payload=[("blob", 1, cls.data)])
            stream = BytesIO()
            write(stream, archive, vault, "a", 1)
            cls.package, _ = cls.db.stage(stream.getvalue())

    def test_cold(self):
        with Pager(self.db, 1) as reader:
            reads = self.db.shards.reads
            self.assertEqual(reader.resident, 0)
            reader.begin(1)
            self.assertEqual(reader.resident, 0)
            first = reader.fault(1)
            self.assertEqual((first.rights, first.pte), (1, (2 << 10) | 19))
            self.assertEqual(self.db.shards.reads-reads, 1)
            self.assertEqual((reader.collectives, reader.transferred, reader.batches), (1, 11, 2))
            self.assertEqual(reader.resident, PAGE)
            self.assertIs(reader.fault(1), first)
            self.assertEqual(reader.read(PAGE-4, 12), self.data[PAGE-4:PAGE+8])
            self.assertEqual(reader.read(PAGE*10, PAGE), self.data[PAGE*10:PAGE*11])
            self.assertEqual(reader.transferred, 11)
            self.assertEqual(reader.read(0, len(self.data)), self.data)
            self.assertEqual(reader.fault(17).page, b"tail"+bytes(PAGE-4))
            self.assertEqual(reader.resident, 18*PAGE)
            with self.assertRaises(ValueError):
                reader.read(len(self.data), 1)
            with self.assertRaises(IndexError):
                reader.fault(-1)
        self.assertEqual(reader.resident, 0)
        with self.assertRaises(ValueError):
            reader.fault(0)

    def test_demand(self):
        with Pager(self.db, 1, fuel=1) as reader, ThreadPoolExecutor(max_workers=8) as tasks:
            pages = list(tasks.map(reader.fault, [4]*20))
            self.assertTrue(all(page is pages[0] for page in pages))
            self.assertEqual(reader.transferred, 1)
            self.assertEqual(reader.collectives, 1)
            self.assertEqual(reader.fault(0).page, self.data[:PAGE])
            self.assertEqual(reader.collectives, 2)

    def test_eviction(self):
        tenant = Tenant(self.db)
        for capacity in (0, 1, 5):
            with Pager(self.db, 1, tenant=tenant, cache_slots=capacity) as reader:
                original = reader.fault(0)
                self.assertEqual(len(reader._packed), capacity)
                self.assertEqual(reader.read(0, len(self.data)), self.data)
                self.assertIs(reader.fault(0), original)
                self.assertLessEqual(len(reader._packed), capacity)
                self.assertGreater(reader.transferred, 18)
        for bad in (-1, 257, False):
            with self.assertRaises(ValueError):
                Pager(self.db, 1, tenant=tenant, cache_slots=bad)

    def test_offers(self):
        # Drive the real offer ABI without installing executable authority.
        class Decisions:
            def choose_live(self, slot, eligible, baseline, ranked, *, fuel):
                return select(slot, (1, 2, 1, fuel), (1, 2, eligible, baseline, ranked))

            def trial(self, fuel):
                return self.choose_live("Polymorph", 3, 0, 1, fuel=fuel)

            def finish(self, decision, hits, tail_us):
                self.sample = (decision.index, hits, tail_us)

        choices = Decisions()
        with Pager(self.db, 1, tenant=choices, cache_slots=2) as reader:
            self.assertEqual(reader.fault(3).page, self.data[3*PAGE:4*PAGE])
            self.assertEqual(reader.transferred, 11)
            for i in (2, 4):
                self.assertEqual(reader.fault(i).rights, 1)
            self.assertEqual(reader.transferred, 11)
        self.assertEqual(choices.sample[:2], (1, 2))
        self.assertIsNotNone(choices.sample[2])
        with Pager(self.db, 1, tenant=choices, fuel=0) as reader:
            reader.fault(3)
            self.assertEqual(reader.transferred, 1)

    def test_cancel(self):
        with Pager(self.db, 1) as reader:
            def stop():
                if reader.transferred:
                    raise InterruptedError()
            with self.assertRaises(InterruptedError):
                reader.fault(0, stop)
            self.assertEqual(reader.resident, 0)
            self.assertEqual(reader.fault(0).page, self.data[:PAGE])
            self.assertEqual(reader.transferred, 11)

    def test_unmapped(self):
        with Pager(self.db, 1) as reader:
            key = self.package.header.records[reader.file.leaves[3]]
            location = self.db.shards.locations[key]
            with location.path.open("r+b", buffering=0) as file:
                pos = location.lba*PAGE
                file.seek(pos)
                data = file.read(PAGE)
                try:
                    file.seek(pos)
                    file.write(bytes([data[0]^1]))
                    with self.assertRaises(ValueError):
                        reader.fault(0)
                    self.assertEqual(reader.resident, 0)
                finally:
                    file.seek(pos)
                    file.write(data)
        with Pager(self.db, 1) as reader:
            self.assertEqual(reader.fault(3).page, self.data[3*PAGE:4*PAGE])

    def test_pipe(self):
        for body in (b"", REQUEST.pack(0, 1, PAGE)+bytes(PAGE), REQUEST.pack(1, 1, 9*PAGE),
                     REQUEST.pack(1, 1, PAGE)+bytes(PAGE-1), REQUEST.pack(1, 1, PAGE)+bytes(PAGE+1)):
            proc = subprocess.run([worker()], input=body, capture_output=True, timeout=30)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(proc.stdout, b"")


if __name__ == "__main__":
    unittest.main(verbosity=2)

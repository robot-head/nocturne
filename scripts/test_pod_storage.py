from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from oxbow import Volume
from pod_ledger import Group, Op, Window
from pod_storage import Entry, Queue, decode, digest, encode, format_pod, head
from pod_transport import PAGE
from wallet import Right, Wallet


class Storage(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))/"pod"
        self.admin = Wallet(Right.POD | Right.ADMIN)
        self.fabric = format_pod(self.path, self.admin, nodes=2)
        self.agent = Wallet(Right.POD)
        self.src = b"x"*(16*PAGE)
        self.row = Entry(Group.new(self.fabric, 42, 2, 1, 16), digest(self.src))

    def open(self):
        queue = Queue(self.path, self.agent)
        self.addCleanup(queue.close)
        return queue

    def test_exclusive_and_identity(self):
        with self.assertRaises(PermissionError):
            Queue(self.path, Wallet(Right.ADMIN))
        with self.assertRaises(PermissionError):
            format_pod(self.path/"new", self.agent)
        first = self.open()
        with self.assertRaises(BlockingIOError):
            self.open()
        a, b = self.path/"local1", self.path/"local2"
        a.rename(self.path/"tmp")
        b.rename(a)
        with self.assertRaises(OSError):
            first.persist(self.row, 1, 1, self.src)

    def test_local(self):
        q = self.open()
        q.persist(self.row, 1, 1, self.src)
        q.commit(self.row)
        q.close()
        other = self.open()
        self.assertEqual(other.read(self.row, 1, 1), self.src)
        with self.assertRaises(FileNotFoundError):
            other.read(self.row, 2, 1)
        with self.assertRaises(OSError):
            other.persist(self.row, 2, 1, b"y" * len(self.src))
        with Volume(self.path/"local1") as local:
            local.write(local.list()[1].name, b"y"*8*PAGE)
        with self.assertRaises(OSError):
            other.read(self.row, 1, 1)
        self.assertNotIn(self.src[:256], (self.path/"queue").read_bytes())

    def test_progress(self):
        q = self.open()
        q.persist(self.row, 1, 1, self.src)
        with patch("pod_storage.install", side_effect=OSError("stopped after append")):
            with self.assertRaises(OSError):
                q.commit(self.row)
        with self.assertRaises(RuntimeError):
            q.commit(self.row)
        q.close()
        self.assertEqual(head(self.path)[1], 1)
        recovered = self.open()
        self.assertEqual(recovered.entries, {42: self.row})
        self.assertEqual(head(self.path)[1], 2)
        self.assertEqual(recovered.read(self.row, 1, 1), self.src)

    def test_rollback(self):
        old = (self.path/"queue").read_bytes()
        q = self.open()
        q.persist(self.row, 1, 1, self.src)
        q.commit(self.row)
        q.close()
        (self.path/"queue").write_bytes(old)
        with self.assertRaises(OSError):
            self.open()

    def test_wire(self):
        q = self.open()
        a = self.row.state.step(Op.MOVE, peer=2, kind=Window.TYPE2, key=42)
        b = Group.new(self.fabric, 43, 2, 1, 16).step(Op.COPY, peer=2, kind=Window.HDM, key=78)
        rows = {42: Entry(a, self.row.digest), 43: Entry(b, self.row.digest)}
        with self.assertRaises(OSError):
            decode(self.fabric, encode(self.fabric, 2, q.tag, q.nodes, rows))
        data = encode(self.fabric, 2, q.tag, q.nodes, {42: self.row})
        for size in range(len(data)):
            with self.assertRaises(OSError):
                decode(self.fabric, data[:size])
        with self.assertRaises(OSError):
            decode(self.fabric, data+b"!")


if __name__ == "__main__":
    unittest.main()

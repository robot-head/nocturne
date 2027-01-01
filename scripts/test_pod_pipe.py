"""Vesh reductions can move between pod nodes at any durable page boundary."""
import json
import multiprocessing
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pod import Cut, Interrupted, Pod
from pod_ledger import Window
from pod_pipe import CURSOR, HEADER, Pipe, advance, create, load, stage
from pod_storage import format_pod
from pod_transport import PAGE
from rv64 import ROOT
from wallet import Right, Wallet


LITERAL = b"vscan aba |>> vrel --count --sum=offset"
SLOW = (ROOT/"examples/vesh/slow.vesh").read_bytes()
USER = Wallet(Right.POD)
ADMIN = Wallet(Right.POD | Right.ADMIN)


def power_loss(directory, lease, point):
    def die(cut, seen):
        if seen is point:
            os._exit(42)

    with patch("pod_pipe.stop", die), Pod(directory, USER) as remote:
        advance(remote, lease)


class PipeService(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))/"pod"
        format_pod(self.path, ADMIN, nodes=3)

    def test_switch_node_between_pages(self):
        with Pod(self.path, ADMIN) as pod:
            opened = create(pod, 42, 1, LITERAL, capacity=2)
            data = b"x"*(PAGE-2)+b"ababa"
            staged = stage(pod, opened, 0, 0, data, final=True)
        with Pod(self.path, USER) as pod:
            active = advance(pod, staged)
            state = load(pod, active)
            self.assertEqual(state.pending, b"aba")
            expected = dict(phase="staged", service=state.progress()["service"], pages=1,
                            queued=3, offset=PAGE, rows=0, result=None, capacity=2*PAGE, final=True)
            self.assertEqual(state.progress(), expected)
            with self.assertRaises(Interrupted):
                pod.transfer(active, 2, kind=Window.HDM, cut=Cut.SYNCED)
        with Pod(self.path, ADMIN) as pod:
            old = pod.recover(42).lease()
            self.assertEqual(old.owner, 1)
            self.assertEqual(load(pod, old).progress(), expected)
            with self.assertRaises(Interrupted):
                pod.transfer(old, 2, kind=Window.HDM, cut=Cut.PERSISTED)
        with Pod(self.path, ADMIN) as pod:
            new = pod.recover(42).lease()
            self.assertEqual(new.owner, 2)
            self.assertEqual(load(pod, new), state)
            for stale in (opened, staged, active, old):
                with self.assertRaises(PermissionError):
                    advance(pod, stale)
            done = advance(pod, new)
            done = pod.transfer(done, 3)
            self.assertEqual(load(pod, done).progress(), expected | dict(
                phase="closed", pages=2, queued=0, offset=len(data), rows=2, final=False,
                result=dict(count=2, sum=8190)))
            with self.assertRaises(ValueError):
                advance(pod, done)
            with self.assertRaises(ValueError):
                stage(pod, done, len(data), 2, b"", final=True)

    def test_real_process_loss(self):
        with Pod(self.path, ADMIN) as pod:
            old = create(pod, 42, 1, SLOW)
            data = b"1,2,80,4,5,6\r\n2,3,50,4,5,6"
            old = stage(pod, old, 0, 0, data, final=True)
        for point in (Cut.BEFORE_PERSIST, Cut.LOST_REPLY):
            worker = multiprocessing.get_context("spawn").Process(
                target=power_loss, args=(self.path, old, point))
            worker.start()
            try:
                worker.join(180)
                self.assertEqual(worker.exitcode, 42)
            finally:
                if worker.is_alive():
                    worker.terminate()
                    worker.join()
                worker.close()
            with Pod(self.path, ADMIN) as pod:
                lease = pod.recover(42).lease()
                state = load(pod, lease)
                if point == Cut.BEFORE_PERSIST:
                    self.assertEqual(lease, old)
                    self.assertEqual(state.pending, data)
                    self.assertEqual(state.progress()["pages"], 0)
                else:
                    self.assertEqual(lease.epoch, old.epoch+1)
                    self.assertEqual(state.pending, b"")
                    self.assertEqual(state.progress()["result"], dict(count=2, sum=130))
                    with self.assertRaises(PermissionError):
                        advance(pod, old)

    def test_differential(self):
        cases = [
            (b"vscan |> vrel --count", (b"",)),
            (b"vscan |> vrel --sum=length", (b"\xff\r", b"\n\na", b"b\r", b"")),
            (b"vscan |> vrel --field=@length --ge=1 --sum=offset --count",
             (b"\x00"*4095+b"\r\n", b"\nxx", b"\n")),
            (b"vscan aba |>> vrel --field=@line --ge=2 |> vrel --count --sum=offset",
             (b"aba\nab", b"ab", b"a")),
            (SLOW, (b"1,2,7,0,0,0\r", b"\n2,3,5", b"2,0,0,2\r", b"\n")),
            (SLOW, (b"1,2,18446744073709551", b"615,3,4,5\n1,2,60,3,4,5", b"")),
            (b'vscan --metrics |>> vrel --field=@latency_us --gt=17 --project="latency_us,service_id"'
             b" |>> vrel --field=@service_id --lt=9 --count --sum=latency_us",
             (b"0,2,42,0,0,0\n", b"0,10,80,0,0,0\n0,1,17,0,0,0\n")),
        ]
        for i, (source, chunks) in enumerate(cases):
            with self.subTest(service=source, chunks=len(chunks)):
                expected = subprocess.check_output(
                    [ROOT/"bin/vesh", "-c", source.decode()], input=b"".join(chunks), timeout=180)
                with Pod(self.path, ADMIN) as pod:
                    lease = create(pod, i+1, 1, source, capacity=2)
                for index, chunk in enumerate(chunks):
                    with Pod(self.path, USER) as pod:
                        here = load(pod, lease).progress()
                        lease = stage(pod, lease, here["offset"], here["rows"], chunk,
                                      final=index+1 == len(chunks))
                        while load(pod, lease).status() == 2:
                            lease = advance(pod, lease)
                        end = load(pod, lease).progress()
                        if index+1 < len(chunks):
                            self.assertIsNone(end["result"])
                self.assertEqual(end["offset"], sum(map(len, chunks)))
                self.assertEqual(end["phase"], "closed")
                self.assertEqual(end["result"], json.loads(expected))

    def test_reject_and_rollback(self):
        with Pod(self.path, USER) as pod, self.assertRaises(PermissionError):
            create(pod, 42, 1, SLOW)
        with Pod(self.path, ADMIN) as pod:
            for invalid in (0, True, 9):
                with self.assertRaises(ValueError):
                    create(pod, 42, 1, SLOW, capacity=invalid)
            with self.assertRaises(ValueError):
                create(pod, 42, 1, b"vscan --metrics")
            first = create(pod, 42, 1, SLOW, capacity=1)
            for offset, rows, data in ((0, 0, b""), (0, 0, bytes(PAGE+1)),
                                       (1, 0, b"x"), (0, 1, b"x"), (-1, 0, b"x")):
                with self.assertRaises(ValueError):
                    stage(pod, first, offset, rows, data)
            second = stage(pod, first, 0, 0, b"1,2,42,3,4,5\n1,0,broken", final=True)
            image = pod.load(second)
            with self.assertRaises(ValueError):
                stage(pod, second, 0, 0, b"x")
            for _ in range(2):
                with self.assertRaisesRegex(ValueError, "rejected the staged page"):
                    advance(pod, second)
                self.assertEqual(pod.load(second), image)
                self.assertIsNone(load(pod, second).progress()["result"])

    def test_encoding(self):
        with Pod(self.path, ADMIN) as pod:
            first = create(pod, 1, 2, LITERAL)
            lease = stage(pod, first, 0, 0, bytes(PAGE*8), final=True)
            raw = pod.load(lease)
            self.assertEqual(Pipe.restore(lease, raw).encode(), raw)
            for i in (0, 8, 16, 24, 28, 32, 52, HEADER.size+8*15, HEADER.size+8*18,
                      HEADER.size+CURSOR.size, len(raw)-1):
                bad = bytearray(raw)
                bad[i] ^= 1
                with self.subTest(i=i), self.assertRaises(ValueError):
                    Pipe.restore(lease, bytes(bad))
            for bad in (raw[:-1], raw+bytes(PAGE), b""):
                with self.assertRaises(ValueError):
                    Pipe.restore(lease, bad)
            for page in range(8):
                lease = advance(pod, lease)
                self.assertEqual(load(pod, lease).progress()["pages"], page+1)
            self.assertEqual(load(pod, lease).progress()["result"], dict(count=0, sum=0))


if __name__ == "__main__":
    unittest.main(verbosity=2)

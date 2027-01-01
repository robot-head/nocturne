"""Crash points use actual Oxbow volumes, native RDMA and typed sessions."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import multiprocessing
import os
import unittest

import oxbow
from pod import Cut, Interrupted, Pod
from pod_ledger import Op, Rejected, Window
from pod_storage import format_pod
from pod_transport import PAGE
from wallet import Right, Wallet


def power_loss(directory, lease, point):
    def die(cut, seen):
        if point is seen:
            os._exit(42)

    with patch("pod.stop", die), Pod(directory, Wallet(Right.POD)) as remote:
        remote.transfer(lease, 2, kind=Window.HDM)


class Service(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))/"pod"
        self.admin = Wallet(Right.POD | Right.ADMIN)
        self.user = Wallet(Right.POD)
        self.data = bytes(range(256)) * (PAGE//256)
        format_pod(self.path, self.admin, nodes=3)
        with self.open() as pod:
            self.initial = pod.create(42, 1, self.data)

    def open(self):
        return Pod(self.path, self.admin)

    def test_reconcile(self):
        with Pod(self.path, self.user) as user, self.assertRaises(PermissionError):
            user.reconcile(1)
        with self.open() as pod:
            extra = pod.create(81, 3, self.data)
            for lease, cut in ((self.initial, Cut.PERSISTED), (extra, Cut.BEFORE_PERSIST)):
                with self.assertRaises(Interrupted):
                    pod.transfer(lease, 2, cut=cut)
            begin = pod.reconcile(0)
            self.assertEqual(begin.pending_repairs, 10)
            self.assertEqual(begin.serviced, ())
            for n in (True, -1, 65537, 2**64):
                with self.assertRaises(Rejected):
                    pod.reconcile(n)
            self.assertEqual(begin, pod.reconcile(0))
        for index in range(10):
            with self.open() as pod:
                p = pod.reconcile(1)
                self.assertEqual(p.serviced, (42 if index % 2 == 0 else 81,))
                self.assertEqual(p.observed_epoch, begin.observed_epoch+index+1)
                self.assertEqual(p.desired_epoch, begin.desired_epoch)
                self.assertEqual(p.pending_repairs, 9-index)
                self.assertEqual(pod.inspect(42).repairs()+pod.inspect(81).repairs(),
                                 p.pending_repairs)
        with self.open() as pod:
            self.assertEqual(pod.reconcile(65536), pod.reconcile(0))
            self.assertEqual(pod.inspect(42).owner, 2)
            self.assertEqual(pod.inspect(81).owner, 3)
            for group in (42, 81):
                self.assertEqual(pod.load(pod.inspect(group).lease()), self.data)

    def test_handoff(self):
        with Pod(self.path, self.user) as pod:
            first = self.initial
            for action in (lambda: pod.inspect(42), lambda: pod.recover(42),
                           lambda: pod.create(2, 2, self.data), lambda: pod.revoke(42),
                           pod.collect):
                with self.assertRaises(PermissionError):
                    action()
            second = pod.transfer(first, 2)
            self.assertEqual(second.owner, 2)
            with self.assertRaises(PermissionError):
                pod.load(first)
            with self.assertRaises(Rejected):
                pod.transfer(second, 2)
            self.assertEqual(pod.load(second), self.data)
            with self.assertRaises(Rejected):
                pod.save(second, b"x")
            third = pod.save(second, b"y"*PAGE)
            next_lease = pod.transfer(third, 3, action=Op.COPY, kind=Window.HDM)
            self.assertEqual(next_lease.owner, 2)
            with self.assertRaises(PermissionError):
                pod.save(third, self.data)
        with self.open() as pod:
            self.assertEqual(pod.inspect(42).replica, 3)
            self.assertEqual(pod.load(next_lease), b"y"*PAGE)
            pod.collect()
            for i, count in ((1, 0), (2, 1), (3, 1)):
                with oxbow.Volume(self.path/f"local{i}") as fs:
                    self.assertEqual(len(fs.list()), count)
            dead = pod.revoke(42)
            self.assertEqual(dead.owner | dead.replica, 0)
            self.assertEqual(pod.revoke(42), dead)
            with self.assertRaises(PermissionError):
                pod.load(next_lease)
            with self.assertRaises(Rejected):
                pod.create(42, 3, self.data)

    def test_all_cuts(self):
        for i, cut in enumerate(Cut):
            if cut == Cut.NONE:
                continue
            with self.subTest(cut=cut):
                with self.open() as pod:
                    before = pod.inspect(42).lease()
                    peer = 3-before.owner
                    with self.assertRaises(Interrupted) as lost:
                        pod.transfer(before, peer, cut=cut, kind=Window.HDM if i%2 else Window.TYPE2)
                    self.assertEqual(lost.exception.point, cut)
                    with self.assertRaises(PermissionError):
                        pod.load(before)
                    held = pod.inspect(42)
                    self.assertEqual(bool(held.mask), cut != Cut.LOST_REPLY)
                with self.open() as reopened:
                    g = reopened.recover(42)
                    prior = cut in (Cut.PREPARED, Cut.BEFORE_WRITE, Cut.BEFORE_PERSIST, Cut.SYNCED)
                    self.assertEqual(g.owner, before.owner if prior else peer)
                    self.assertEqual((g.epoch, g.mask, g.action), (before.epoch+1, 0, 0))
                    self.assertEqual(reopened.load(g.lease()), self.data)
                    self.assertEqual(reopened.recover(42), g)
                    with self.assertRaises(PermissionError):
                        reopened.load(before)

    def test_true_fail_stop(self):
        for point in (Cut.PREPARED, Cut.SYNCED, Cut.PERSISTED):
            with self.open() as pod:
                old = pod.inspect(42).lease()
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
            with self.open() as pod:
                after = pod.recover(42).lease()
                self.assertEqual(after.owner, 2 if point == Cut.PERSISTED else 1)
                self.assertEqual(pod.load(after), self.data)

    def test_exclusive_writer(self):
        with self.open() as pod, ThreadPoolExecutor(max_workers=2) as pool:
            def move(target):
                try:
                    return pod.transfer(self.initial, target)
                except PermissionError:
                    return None

            results = [x for x in pool.map(move, (2, 3)) if x]
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0], pod.inspect(42).lease())
            self.assertEqual(pod.load(results[0]), self.data)

    def test_unavailable_provider(self):
        with self.open() as pod:
            with patch("pod.write", side_effect=OSError("provider lost")):
                with self.assertRaises(OSError):
                    pod.transfer(self.initial, 2)
            with self.assertRaises(BlockingIOError):
                pod.recover(42)
            self.assertTrue(pod.inspect(42).mask)
        with self.open() as pod:
            self.assertEqual(pod.recover(42).owner, 1)

    def test_capacity_and_revocation(self):
        with self.open() as pod:
            large = self.data*16
            for i in range(4):
                lease = pod.create(100+i, 1, large)
                with self.assertRaises(Interrupted):
                    pod.transfer(lease, 2, cut=Cut.PREPARED)
            with self.assertRaises(Rejected):
                pod.transfer(self.initial, 2)
            self.assertEqual(pod.load(self.initial), self.data)
            self.assertEqual(pod.recover(100).mask, 0)
            with self.assertRaises(Interrupted):
                pod.transfer(self.initial, 2, cut=Cut.PERSISTED)
            self.assertEqual(pod.revoke(42).owner, 0)
            self.assertEqual(pod.recover(42).mask, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

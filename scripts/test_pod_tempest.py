"""Check single-owner visibility against Tempest's independent register oracle."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
import unittest

from pod import Cut, Interrupted, Pod
from pod_storage import format_pod
from pod_transport import PAGE
from rv64 import VESPER
from wallet import Right, Wallet


class History:
    def __init__(self):
        self.rows = []
        self.lock = Lock()

    def event(self, process, phase, **fields):
        with self.lock:
            self.rows.append(dict(process=process, type=phase, time=len(self.rows)+1, **fields))

    def read(self, pod):
        self.event(0, "invoke", f="read", key=42)
        lease = pod.inspect(42).lease()
        self.event(0, "ok", value=lease.owner)
        return lease

    def move(self, pod, lease, target, *, barrier=None, cut=Cut.NONE):
        self.event(target, "invoke", f="write", key=42, value=target)
        if barrier:
            barrier.wait(30)
        try:
            pod.transfer(lease, target, cut=cut)
        except PermissionError:
            self.event(target, "fail")
            return False
        except Interrupted:
            # The requester lost the reply. Never infer success or failure
            # from the test's choice of interruption point.
            self.event(target, "info")
            return None
        self.event(target, "ok")
        return True


def judge(path, rows):
    path.write_text("".join(json.dumps(row, separators=(",", ":"))+"\n" for row in rows))
    tool = os.environ.get("VESPER_TEMPEST")
    command = [tool] if tool else [VESPER, "tempest"]
    result = subprocess.run([*command, "check", "register", path], capture_output=True,
                            text=True, timeout=120)
    if result.returncode not in (0, 1):
        raise ValueError("Tempest declined the history "+result.stdout+result.stderr)
    return result.returncode, json.loads(result.stdout)


class Ownership(unittest.TestCase):
    def test_migration_history(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        wallet = Wallet(Right.POD | Right.ADMIN)
        path, trace = folder/"pod", folder/"history.jsonl"
        format_pod(path, wallet, nodes=3)
        h = History()
        data = bytes(range(256))*(PAGE//256)
        with Pod(path, wallet) as pod:
            h.event(1, "invoke", f="write", key=42, value=1)
            initial = pod.create(42, 1, data)
            h.event(1, "ok")
            self.assertEqual(initial, h.read(pod))
            with ThreadPoolExecutor(max_workers=2) as pool:
                barrier = Barrier(2)
                choices = list(pool.map(lambda n: h.move(pod, initial, n, barrier=barrier), (2, 3)))
            self.assertCountEqual(choices, [True, False])
            active = h.read(pod)
            self.assertEqual(pod.load(active), data)
            self.assertIsNone(h.move(pod, active, 1, cut=Cut.BEFORE_PERSIST))
        with Pod(path, wallet) as pod:
            pod.reconcile(5)
            current = h.read(pod)
            self.assertEqual(current.owner, active.owner)
            self.assertIsNone(h.move(pod, current, 1, cut=Cut.PERSISTED))
        with Pod(path, wallet) as pod:
            pod.reconcile(5)
            recovered = h.read(pod)
            self.assertEqual(recovered.owner, 1)
            self.assertTrue(h.move(pod, recovered, 5-active.owner))
            observed = h.read(pod)
            self.assertEqual(pod.load(observed), data)
        self.assertEqual(judge(trace, h.rows), (0, {"verdict": "linearizable"}))
        stale = h.rows[:-1]+[dict(h.rows[-1], value=active.owner)]
        self.assertEqual(judge(trace, stale), (1, {"verdict": "not-linearizable", "key": 42}))


if __name__ == "__main__":
    unittest.main(verbosity=2)

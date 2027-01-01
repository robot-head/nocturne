from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from chronicle import Cursor, Op as Effect, Record, Trace
from pod import Cut, Interrupted, Pod
from pod_ledger import Op, Rejected
from pod_storage import format_pod
from pod_trace import Capture, SOURCE, audit
from pod_transport import Drop, PAGE
from wallet import Wallet, Right


class Handoffs(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))/"pod"
        admin = Wallet(Right.POD | Right.ADMIN | Right.TRACE)
        format_pod(self.path, admin)
        self.pages = b"p" * PAGE
        self.pod = self.enterContext(Pod(self.path, admin))
        self.lease = self.pod.create(8, 1, self.pages)

    def test_receipts(self):
        for cut in Cut:
            with self.subTest(cut=cut):
                log = Capture()
                g = self.pod.recover(8)
                if cut == Cut.NONE:
                    self.pod.transfer(g.lease(), 3-g.owner, capture=log)
                else:
                    with self.assertRaises(Interrupted):
                        self.pod.transfer(g.lease(), 3-g.owner, cut=cut, capture=log)
                saved = log.seal()
                evidence = audit(*saved)
                after = self.pod.inspect(8)
                self.assertEqual(evidence.state, after)
                history = Trace.load(SOURCE, *saved)
                if evidence.outcome == Drop.NONE:
                    view = Cursor(history).move(3)
                    self.assertEqual(view.frame(3-g.owner, 0, PAGE).memory, self.pages)
                    self.assertEqual(view.frame(g.owner).peer, 3-g.owner)
                    self.assertEqual(view.move(2).frame(3-g.owner, 0, PAGE).memory, bytes(PAGE))
                self.assertEqual(self.pod.inspect(8), after)

    def test_denied(self):
        self.pod.close()
        with Pod(self.path, Wallet(Right.POD)) as agent:
            with self.assertRaises(PermissionError):
                agent.transfer(self.lease, 2, capture=Capture())
            self.assertEqual(agent.load(self.lease), self.pages)

    def test_mismatched_payload(self):
        log = Capture()
        new = self.pod.transfer(self.lease, 2, action=Op.COPY, capture=log)
        with self.assertRaises(Rejected):
            self.pod.transfer(new, 2, capture=log)
        events = Trace.load(SOURCE, *log.seal()).events
        for changed in range(len(events)):
            other = Record(SOURCE)
            for i, event in enumerate(events):
                reply = event.reply
                if i == changed:
                    reply = reply[:-1] + b"!" if event.op == Effect.CXL else reply[:-1]
                other.call(event.op, event.capsule, event.site, event.request, lambda: reply)
            with self.assertRaises(ValueError):
                audit(*other.seal())


if __name__ == "__main__":
    unittest.main(verbosity=2)

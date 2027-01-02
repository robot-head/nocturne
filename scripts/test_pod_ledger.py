"""Explore every fence, completion, abort and revocation interleaving."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from pod_ledger import DURABLE, EVENT, RETIRED, STATE, Group, Op, Rejected, Window, clock, engine, horizon


class Ledger(unittest.TestCase):
    def setUp(self):
        self.base = Group.new(100, 42, 8, 1, 16)

    def start(self, op=Op.MOVE, kind=Window.TYPE2, **kw):
        return self.base.step(op, kind=kind, peer=8, key=0x80010001, **kw)

    def test_repair_horizon(self):
        limit = 2**64-1
        for remaining in range(41):
            for ticks in (0, 1, max(remaining-1, 0), remaining, remaining+1, 65536):
                self.assertEqual(horizon(limit-remaining, remaining, ticks), min(remaining, ticks))
            if remaining:
                with self.assertRaises(Rejected):
                    horizon(limit-remaining+1, remaining, 0)
        for bad in ((limit, 1, 1), (0, 41, 1), (0, 0, 65537)):
            for library in (clock(), engine()):
                self.assertEqual(library.call("horizon", *bad), limit)
            with self.assertRaises(Rejected):
                horizon(*bad)
        with patch("pod_ledger.clock") as wrong:
            wrong.return_value.call.return_value = 2
            with self.assertRaisesRegex(Rejected, "disagrees"):
                horizon(4, 5, 3)

    def test_bitmap(self):
        with self.assertRaises(Rejected):
            self.start(extra=0x5555555555555555)
        for pages in (0, 17, 65, 2**64-1):
            self.assertFalse(engine().call("reserve", 0, pages))
        used = 0
        for at in range(0, 64, 16):
            item = self.start(extra=used)
            self.assertEqual(item.mask, 0xffff << at)
            used |= item.mask
        self.assertFalse(engine().call("reserve", used, 1))

    def test_stale_evidence(self):
        active = self.start()
        request = active.request(Op.INVALIDATE)
        for i in range(1, 11):
            values = list(EVENT.unpack(request))
            values[i] ^= 1 << 16
            with self.assertRaises(Rejected):
                active.apply(EVENT.pack(*values))
        revoked = active.step(Op.REVOKE)
        with self.assertRaises(Rejected):
            revoked.step(Op.PERSIST)
        for event in (Op.INVALIDATE, Op.DRAIN):
            revoked = revoked.step(event)
        for hart in (1, 8):
            revoked = revoked.step(Op.HART, extra=hart)
        dead = revoked.step(Op.FINISH)
        self.assertEqual(dead.owner, 0)
        for op in Op:
            with self.assertRaises(Rejected):
                dead.step(op)
        with self.assertRaises(PermissionError):
            dead.lease()

    def test_rotation(self):
        updated = self.base.step(Op.SAVE)
        self.assertNotEqual(updated.lease(), self.base.lease())
        self.assertEqual(updated.image, updated.sequence)
        again = updated.step(Op.MOVE, kind=Window.TYPE2, peer=8, key=0x80010001)
        with self.assertRaises(Rejected):
            again.apply(self.start().request(Op.INVALIDATE))
        exhausted = replace(updated, sequence=2**64-1, epoch=2**64-1)
        for op in (Op.MOVE, Op.COPY, Op.SAVE, Op.REVOKE):
            with self.assertRaises(Rejected):
                exhausted.step(op)
        for bad in (0, -1, 9, 1, True):
            with self.assertRaises(Rejected):
                self.base.step(Op.COPY, kind=Window.HDM, key=7, peer=bad)
        with self.assertRaises(Rejected):
            self.base.step(Op.MOVE, kind=Window.HDM, key=2**32 + 42, peer=7)

    def test_validation(self):
        s = self.start()
        for wrong in (replace(s, mask=0), replace(s, mask=0x17fff),
                      replace(s, key=0), replace(s, phase=3), replace(s, waiting=4),
                      replace(s, replica=s.owner), replace(s, action=4),
                      replace(self.base, key=1), replace(self.base, epoch=2)):
            with self.assertRaises(Rejected):
                Group.load(wrong.encode())
        for invalid in (b"", b"0"*STATE.size, s.encode()+b"\0"):
            with self.assertRaises(Rejected):
                Group.load(invalid)
        out = bytearray(b"z"*STATE.size)
        self.assertFalse(engine().call("step", s.encode(), s.request(Op.DRAIN), out))
        self.assertEqual(out, b"z"*STATE.size)

    def test_explore(self):
        for op in (Op.MOVE, Op.COPY):
            for kind in Window:
                self.explore(op, kind)

    def explore(self, op, kind):
        todo = [self.start(op, kind)]
        seen, answers = set(), set()
        while todo:
            state = todo.pop()
            if state in seen:
                continue
            seen.add(state)
            self.assertEqual(state, Group.load(state.encode()))
            self.assertEqual(state.epoch, self.base.epoch+1)
            if not state.action:
                answers.add((state.owner, state.replica, state.image))
                self.assertFalse(state.mask | state.waiting | state.repairs())
                continue
            with self.assertRaises(PermissionError):
                state.lease()
            self.assertEqual(state.mask, 65535)
            self.assertEqual(state.image, self.base.image)
            fence = state.phase & 3
            cases = [(Op.PERSIST, 0, state.phase == 0 and state.action != Op.REVOKE),
                     (Op.REVOKE, 0, state.action != Op.REVOKE),
                     (Op.INVALIDATE, 0, fence == 0), (Op.DRAIN, 0, fence == 1),
                     (Op.FINISH, 0, fence == RETIRED and not state.waiting)]
            cases.extend((Op.HART, i, bool(state.waiting & (1 << (i-1)))) for i in (1, 2, 8))
            for action, value, enabled in cases:
                if not enabled:
                    with self.assertRaises(Rejected):
                        state.step(action, extra=value)
                    continue
                next_state = state.step(action, extra=value)
                self.assertNotEqual(next_state, state)
                progress = int(action not in (Op.REVOKE, Op.PERSIST))
                self.assertEqual(next_state.repairs()+progress, state.repairs())
                if action == Op.FINISH:
                    if state.action == Op.REVOKE:
                        self.assertFalse(next_state.owner)
                    elif not state.phase & DURABLE:
                        self.assertEqual(next_state.owner, 1)
                        self.assertFalse(next_state.replica)
                    elif op == Op.COPY:
                        self.assertEqual((next_state.owner, next_state.replica), (1, 8))
                    else:
                        self.assertEqual(next_state.owner, 8)
                todo.append(next_state)
        self.assertEqual(len(seen), 39)
        self.assertEqual(answers, {(1, 0, 1), (0, 0, 1), (8, 0, 2) if op == Op.MOVE else (1, 8, 1)})


if __name__ == "__main__":
    unittest.main()

from dataclasses import replace
from struct import pack
import subprocess
import unittest

from atelier_review import Action
from glass_input import Focus, Gesture, Offer, Seat, worker
from wallet import RW, Right


class Input(unittest.TestCase):
    a, b = Focus(2, 1), Focus(3, 2)

    def test_attention(self):
        with Seat() as s:
            s.select(self.a)
            self.assertTrue(s.inject(2, self.a))
            self.assertFalse(s.inject(3, self.a))
            self.assertFalse(s.inject(2, self.b))
            s.physical(Gesture.COPY, revision=1)
            self.assertIsNone(s.offer)
            s.physical(Gesture.ATTENTION)
            self.assertTrue(s.xray)
            self.assertFalse(s.inject(2, self.a))
            s.physical(Gesture.COPY, revision=2)
            s.lock()
            self.assertIsNone(s.offer)
            self.assertFalse(s.confirm(2, 3))
            self.assertFalse(s.confirm(0, 0))
            with self.assertRaises(PermissionError):
                s.select(self.a)
            self.assertTrue(s.confirm(2, 2))
            self.assertFalse(s.xray)
            self.assertFalse(s.inject(2, self.a))
        with self.assertRaises(RuntimeError):
            s.select(self.a)

    def test_transfer(self):
        with Seat() as s:
            s.physical(Gesture.ATTENTION)
            for send, receive in ((Gesture.DRAG, Gesture.DROP), (Gesture.COPY, Gesture.PASTE)):
                s.select(self.a)
                s.physical(send, revision=7)
                s.select(self.b)
                self.assertEqual(s.physical(receive, current=7), Offer(self.a, 7, send == Gesture.DRAG))
                self.assertIsNone(s.physical(receive, current=7))
                for cause in ("revoke", "cancel", "changed", "timeout", "same", "wrong"):
                    s.select(self.a)
                    s.physical(send, revision=3)
                    if cause != "same":
                        s.select(self.b)
                    if cause == "revoke":
                        s.revoke(self.a)
                    if cause == "cancel":
                        s.physical(Gesture.CANCEL)
                        s.physical(Gesture.ATTENTION)
                    if cause == "timeout":
                        for _ in range(256):
                            s.advance()
                    other = Gesture.DROP if receive == Gesture.PASTE else Gesture.PASTE
                    granted = s.physical(other if cause == "wrong" else receive,
                                         current=8 if cause == "changed" else 3)
                    self.assertIsNone(granted)
                    self.assertIsNone(s.physical(receive, current=3))

    def test_action(self):
        with Seat() as s:
            s.select(self.a)
            self.assertFalse(s.physical_action(self.a, 1, 1))
            s.physical(Gesture.ATTENTION)
            self.assertFalse(s.inject(2, self.a))
            self.assertFalse(s.physical_action(self.b, 9, 9))
            self.assertFalse(s.physical_action(self.a, 0, 0))
            self.assertFalse(s.physical_action(self.a, 9, 10))
            self.assertTrue(s.xray)
            s.physical(Gesture.COPY, revision=9)
            self.assertFalse(s.physical_action(self.a, 9, 9))
            s.physical(Gesture.CANCEL)
            s.physical(Gesture.ATTENTION)
            self.assertTrue(s.physical_action(self.a, 9, 9))
            self.assertFalse(s.xray)
            self.assertFalse(s.physical_action(self.a, 9, 9))

    def test_pipe(self):
        for data, expected in ((b"", 0), (pack("<Q", 1), 2), (bytes(80), 3)):
            p = subprocess.run([worker()], input=data, capture_output=True, timeout=10)
            self.assertEqual((p.returncode, p.stdout), (expected, b""))

    def test_shown_plan(self):
        a = Action(41, "39"*32, 8, 2, RW)
        with Seat() as s:
            s.select(self.a)
            self.assertFalse(s.preview(self.a, a))
            s.physical(Gesture.ATTENTION)
            self.assertFalse(s.preview(self.b, a))
            self.assertFalse(s.preview(self.a, replace(a, required=RW | Right.NETWORK)))
            self.assertFalse(s.physical_review(self.a, a))
            for changed in (replace(a, root="73"*32), replace(a, request=42), replace(a, generation=9),
                            replace(a, count=1), replace(a, required=RW ^ Right.CREATE)):
                self.assertTrue(s.preview(self.a, a))
                self.assertFalse(s.preview(self.a, changed))
                self.assertFalse(s.physical_action(self.a, 41, 41))
                self.assertFalse(s.physical_review(self.a, changed))
                self.assertFalse(s.physical_review(self.a, a))
                self.assertTrue(s.xray)
            self.assertTrue(s.preview(self.a, a))
            s.select(self.b)
            s.select(self.a)
            self.assertFalse(s.physical_review(self.a, a))
            self.assertTrue(s.preview(self.a, a))
            self.assertTrue(s.physical_review(self.a, a))
            self.assertFalse(s.physical_review(self.a, a))
            self.assertFalse(s.xray)


if __name__ == "__main__":
    unittest.main(verbosity=2)

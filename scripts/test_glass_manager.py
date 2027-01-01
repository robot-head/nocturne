import unittest

from glass_manager import Manager, Rect
from glass_input import Seat, Gesture


class App:
    def __init__(self):
        self.tick = 1
        self.read = 0
        self.received = []

    def version(self):
        return self.tick

    def has_selection(self):
        return True

    def selection(self, at):
        self.read += 1
        return "text" if at == self.tick else ""

    def paste(self, document):
        self.received.append(document)
        return True


class Windows(unittest.TestCase):
    def setUp(self):
        self.seat = self.enterContext(Seat())
        self.desk = Manager(self.seat, 850, 640)
        self.desk.open(2, Rect(12, 70, 500, 300))
        self.desk.open(3, Rect(235, 120, 460, 248))

    def test_order(self):
        d = self.desk
        self.assertEqual(d.layout((250, 130)).hit.owner, 3)
        d.next()
        self.assertEqual(d.layout((250, 130)).hit.owner, 2)
        initial = d.bounds(2)
        d.maximize(2)
        self.assertEqual(d.bounds(2), d.arena)
        d.place(2, Rect(-20, -50, 0, 17))
        d.maximize(2)
        self.assertEqual(initial, d.bounds(2))
        d.place(2, Rect(3000, 2000, 2000, 2000))
        self.assertEqual(d.bounds(2), d.arena)
        d.resize(640, 440)
        self.assertEqual(d.bounds(2), d.arena)
        d.hide(2)
        self.assertEqual(d.visible(), [3])
        d.hide(3, close=True)
        self.assertFalse(d.front)
        self.assertFalse(d.layout().paint)
        d.focus(2)
        self.assertEqual(d.front, 2)
        self.assertFalse(self.seat.inject(3, self.seat.focus))

    def test_workspace(self):
        d = self.desk
        d.switch(1, move=True)
        self.assertEqual(d.visible(), [3])
        d.switch(2)
        self.assertFalse(d.front)
        d.focus(2)
        self.assertEqual(d.space, 0)
        self.assertEqual(d.visible(), [2])

    def test_drop(self):
        first, second = App(), App()
        d = self.desk
        apps = {2: first, 3: second}

        def action(gesture):
            return d.transfer(gesture, apps)

        self.assertFalse(action(Gesture.COPY))
        action(Gesture.ATTENTION)
        self.assertTrue(action(Gesture.COPY))
        d.focus(2)
        self.assertEqual(second.read, 0)
        self.assertTrue(action(Gesture.PASTE))
        self.assertFalse(action(Gesture.PASTE))
        self.assertEqual(second.read, 1)
        self.assertEqual(first.received[0].text, "text")
        self.assertFalse(first.received[0].frontier)
        self.assertTrue(action(Gesture.DRAG))
        d.focus(3)
        first.tick += 1
        self.assertFalse(action(Gesture.DROP))
        self.assertEqual(first.read, 0)
        self.assertTrue(action(Gesture.COPY))
        d.hide(3, close=True)
        self.assertFalse(action(Gesture.PASTE))
        self.assertEqual(second.read, 1)
        d.open(3, Rect(10, 20, 320, 240))
        self.assertTrue(action(Gesture.DRAG))
        d.focus(2)
        self.assertTrue(action(Gesture.DROP))
        self.assertEqual(second.read, 2)
        action(Gesture.COPY)
        d.switch(1)
        self.assertFalse(self.seat.xray)
        self.assertFalse(self.seat.offer)


if __name__ == "__main__":
    unittest.main(verbosity=2)

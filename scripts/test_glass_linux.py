"""Wayland presentation credit, pause, trusted path and close."""
from time import monotonic
from struct import iter_unpack, unpack_from
import unittest
from unittest.mock import patch

from aegis_vm import Result
from glass_desktop import Desktop, FOLIO, LINUX
from glass_input import Gesture
from glass_linux import LinuxWindow, Port, Presentation
from test_glass_desktop import options
from wayland_bridge import Surface


def run(app, port):
    for value in (11, 22, 33):
        frame = Surface(3, 128, 128, 0xf4ac51, bytes([value, 48, 202, 255])*128*128)
        if not port.present(frame):
            break
    return Result(0, b"", b"", surface=frame)


class Window(unittest.TestCase):
    def start(self, *, interactive=False):
        args = options()
        args.linux_input = interactive
        args.linux_window = "project", "store", "kernel", "/bin/weston-simple-shm"
        self.enterContext(patch.object(LinuxWindow, "_run", run))
        self.desk = self.enterContext(Desktop(args, 1180, 720))
        self.app = self.desk.apps[LINUX]
        self.port = self.app.port
        self.next(1)

    def next(self, number):
        with self.port.condition:
            self.assertTrue(self.port.condition.wait_for(
                lambda: self.port.pending is not None and self.port.pending.number == number, 5))
        self.assertTrue(self.desk.tick())
        self.assertEqual(self.app.frame.number, number)

    def test_display(self):
        self.start()
        d, app = self.desk, self.app
        self.assertTrue(d.animating)
        scene = d.scene()
        packet = scene.finish().packet
        self.assertIn(b"NDF1", packet)
        self.assertIn(bytes.fromhex("ff51acf4"), packet)  # compositor's amber margin, little endian
        self.assertFalse(app.has_selection())
        first = d.linux_frame
        d.linux_presented(Presentation(1, first.surface))
        self.assertIs(app.ticket(), first)
        d.key("f12")
        self.assertFalse(d.animating)
        self.assertIn(b"@nocturne/aegis", d.scene().finish().packet)
        self.assertIsNone(d.linux_frame)
        d.linux_presented(first)
        self.assertIs(app.ticket(), first)
        d.key("escape")
        d.key(" ")
        self.assertFalse(d.animating)
        d.scene()
        self.assertIsNone(d.linux_frame)
        d.key("right")
        d.scene()
        self.assertIs(d.linux_frame, first)
        d.linux_presented(first)
        self.next(2)
        self.assertIsNone(app.ticket())
        d.key(" ")
        d.scene()
        second = d.linux_frame
        d.linux_presented(first)
        self.assertIs(app.ticket(), second)
        d.linux_presented(second)
        self.next(3)
        d.scene()
        d.linux_presented(d.linux_frame)
        app.poll(wait=True)
        self.assertEqual(app.state, "Closed")
        self.assertFalse(d.animating)

    def test_close(self):
        self.start()
        d, app = self.desk, self.app
        d.scene()
        d.desk.hide(LINUX)
        d.linux_presented(d.linux_frame)
        self.assertIsNotNone(app.ticket())
        app.stop()
        app.poll(wait=True)
        self.assertFalse(app.active)
        self.assertIsNone(self.port.pending)

    def test_input_routing(self):
        self.start(interactive=True)
        d, app = self.desk, self.app

        def actions():
            chunk, close = app.seat.take()
            self.assertFalse(close)
            return [(kind, a, b) for kind, _, a, b in iter_unpack("<4I", chunk)]

        d.key("a")
        self.assertEqual(actions(), [])
        d.scene()
        d.linux_presented(d.linux_frame)
        self.assertEqual(actions(), [(2, 1, 0)])
        d.key("a", shift=True)
        d.key("c", ctrl=True, shift=True)
        d.key("v", ctrl=True, shift=True)
        d.key("f1")
        self.assertEqual(actions(), [(6, 30, 1)])
        d.key("b")
        d.key("f12")
        d.key("x")
        self.assertEqual(actions(), [(2, 0, 0)])
        d.key("escape")
        self.assertEqual(actions(), [(2, 1, 0)])
        r = app.paper
        d.pointer("move", r.x+1, r.y+1)
        d.pointer("down", r.x+r.w-1, r.y)
        d.pointer("up", r.x+r.w-1, r.y)
        self.assertEqual(actions(), [(3, 127, 0), (4, 272, 1), (3, 127, 0), (4, 272, 0)])
        d.pointer("move", r.x-1, r.y)
        self.assertEqual(actions(), [(7, 0, 0)])
        d.host_active = False
        d.sync_linux()
        d.key("g")
        self.assertEqual(actions(), [(2, 0, 0)])
        d.host_active = True
        d.key("f")
        d.key("tab", ctrl=True)
        self.assertEqual(actions(), [(2, 0, 0)])

    def test_bounded_queue(self):
        from wayland_seat import Seat, keymap
        self.assertNotIn(b"include", keymap())
        self.assertTrue(keymap().endswith(b"\0"))
        seat = Seat()
        seat.focus(True)
        for _ in range(77):
            seat.key("a")
        self.assertFalse(seat.focused)
        events, closed = seat.take()
        self.assertFalse(closed)
        self.assertEqual(len(events), 16)
        self.assertEqual(events[0], 2)

    def test_paste_intent(self):
        self.start(interactive=True)
        d, app = self.desk, self.app
        d.scene()
        d.linux_presented(d.linux_frame)
        d.desk.focus(FOLIO)
        editor = d.apps[FOLIO].editor
        editor.select(0)
        d.text("send only this")
        editor.select(0, 4)
        d.key("f12")
        app.seat.take()

        def approve():
            d.desk.focus(FOLIO)
            d.key("c", shift=True, ctrl=True)
            self.assertIsNotNone(d.desk.seat.offer)
            d.key("tab", ctrl=True)
            self.assertEqual(d.desk.front, LINUX)
            d.key("v", shift=True, ctrl=True)
            self.assertIsNone(d.desk.seat.offer)
            self.assertEqual(app.pending_paste, b"send")
            self.assertEqual(app.seat.take(), (b"", False))

        approve()
        d.key("tab", ctrl=True)
        self.assertIsNone(app.pending_paste)
        d._gesture(Gesture.DRAG)
        d.key("tab", ctrl=True)
        d._gesture(Gesture.DROP)
        self.assertIsNone(app.pending_paste)
        self.assertIn("Ctrl+Shift+V", d.status)
        approve()
        d.key("escape")
        events, closed = app.seat.take()
        self.assertFalse(closed)
        self.assertEqual(unpack_from("<4I", events)[::2], (2, 1))
        self.assertEqual(unpack_from("<4I", events, 16)[::2], (8, 4))
        self.assertEqual(events[32:], b"send")
        self.assertIsNone(app.pending_paste)
        d.key("v", shift=True, ctrl=True)
        self.assertEqual(app.seat.take(), (b"", False))

    def test_revoke_and_bounds(self):
        from wayland_seat import Seat
        seat = Seat()
        seat.paste(b"deny")
        self.assertEqual(seat.take(), (b"", False))
        seat.focus(True)
        for data in (b"", b"\0", b"\xff", b"x"*4097):
            with self.assertRaises(ValueError):
                seat.paste(data)
        seat.paste(b"x"*4096)
        seat.focus(False)
        self.assertEqual(len(seat.take()[0]), 16)

    def test_timeout(self):
        port = Port()
        port.deadline = monotonic()-1
        with self.assertRaises(TimeoutError):
            port.checkpoint()
        with self.assertRaises(TimeoutError):
            port.present(Surface(3, 1, 1, 0xf4ac51, bytes(4)))
        self.assertIsNone(port.pending)


if __name__ == "__main__":
    unittest.main()

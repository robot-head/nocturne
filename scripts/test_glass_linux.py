"""Wayland presentation credit, pause, trusted path and close."""
from time import monotonic
import unittest
from unittest.mock import patch

from aegis_vm import Result
from glass_desktop import Desktop, LINUX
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
    def start(self):
        args = options()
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
        self.assertIn(b"NDF1", scene.finish().packet)
        self.assertEqual(app.trusted_edge, "f4ac51")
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

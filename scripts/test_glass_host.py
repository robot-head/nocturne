import os
from struct import pack_into
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from glass_desktop import Desktop, FOLIO
from glass_pump import Pump
from glass_sdl import Host
from test_glass_desktop import options


def event(kind, **fields):
    data = bytearray(64)
    pack_into("<I", data, 0, kind)
    for name, value in fields.items():
        offset = int(name[1:])
        if isinstance(value, bytes):
            data[offset:offset+len(value)] = value
        else:
            pack_into("<i", data, offset, value)
    return data


class Sink:
    def __init__(self):
        self.started, self.go = Event(), Event()
        self.copied = self.closed = False

    def render(self, scene, focus, damage, offer):
        self.started.set()
        if not self.go.wait(10):
            raise TimeoutError()
        with memoryview(b"borrowed") as pixels:
            offer(pixels)
        self.copied = True
        return 1

    def close(self):
        self.closed = True


class HostTest(unittest.TestCase):
    def test_input(self):
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_RENDER_DRIVER="software"):
            with Host(840, 630) as host, Desktop(options(), *host.size) as d:
                self.assertEqual(d.desk.front, 2)
                host.dispatch(d, event(0x300, b16=14, b20=ord("k"), b24=0x400))
                host.dispatch(d, event(0x303, b12=b"k"))
                self.assertEqual(d.shell.panel, "palette")
                self.assertFalse(d.shell.query)
                host.dispatch(d, event(0x301, b16=14))
                host.dispatch(d, event(0x200, b12=13))
                self.assertFalse(d.shell.panel)
                host.dispatch(d, event(0x303, b12=b"sysinfo"))
                self.assertEqual(d.console.line, "sysinfo")
                host.dispatch(d, event(0x300, b16=42))
                self.assertEqual(d.console.line, "sysinf")
                host.dispatch(d, event(0x300, b16=69))
                self.assertTrue(d.desk.seat.xray)
                host.dispatch(d, event(0x200, b12=13))
                self.assertFalse(d.desk.seat.xray)
                host.dispatch(d, event(0x200, b12=6, b16=890, b20=662))
                self.assertEqual((d.desk.width, d.desk.height), (890, 662))
                host.dispatch(d, event(0x300, b16=43, b24=64))
                host.dispatch(d, event(0x301, b16=43))
                self.assertEqual(d.desk.front, FOLIO)
                host.dispatch(d, event(0x303, b12="π".encode()))
                self.assertTrue(d.apps[FOLIO].editor.dirty)
                host.dispatch(d, event(0x200, b12=14))
                host.dispatch(d, event(0x100))
                self.assertFalse(d.quit)
                host.dispatch(d, event(0x100))
                self.assertTrue(d.quit)
                host.latch(24, 13, bytes(24*13*4))
                host.latch(23, 13, bytes(23*13*4))
                with self.assertRaises(ValueError):
                    host.latch(32, 22, b"")

    def test_fences(self):
        for action in ("copy", "resize", "close", "xray", "failed"):
            display = Sink()
            borrowed = []
            scene = SimpleNamespace(width=60, height=60)
            layout = SimpleNamespace(width=60, height=60, front=3, seat=SimpleNamespace(xray=False))
            desktop = SimpleNamespace(desk=layout, pending=True, scene=lambda: scene, damage=1)
            shown = []
            desktop.linux_frame = object()
            desktop.linux_presented = shown.append
            desktop.presented = lambda _: None

            def latch(width, height, buf):
                self.assertEqual((width, height), (60, 60))
                self.assertFalse(display.copied)
                self.assertEqual(bytes(buf), b"borrowed")
                borrowed.append(buf)
                if action == "failed":
                    raise InterruptedError()

            with Pump(display) as pump:
                self.assertTrue(pump.submit(desktop))
                self.assertTrue(display.started.wait(10))
                self.assertFalse(pump.submit(desktop))
                if action == "resize":
                    layout.width += 1
                if action == "xray":
                    layout.seat.xray = True
                display.go.set()
                if action != "close":
                    def dispatch():
                        for _ in range(300):
                            pump.poll(desktop, latch)
                            if pump.flight is None:
                                return
                            try:
                                pump.flight.result(.01)
                            except TimeoutError:
                                pass
                        self.fail("display blocked")
                    if action == "failed":
                        with self.assertRaises(InterruptedError):
                            dispatch()
                    else:
                        dispatch()
            self.assertEqual(len(borrowed), int(action in ("copy", "failed")))
            self.assertEqual(shown, [desktop.linux_frame] if action == "copy" else [])
            if borrowed:
                with self.assertRaises(ValueError):
                    bytes(borrowed[0])
            self.assertTrue(display.closed and display.copied)


if __name__ == "__main__":
    unittest.main(verbosity=2)

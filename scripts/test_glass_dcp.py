"""Exercise the virtual panel with Vello and a signed firmware descriptor."""
from struct import unpack_from
import unittest

from dcp_model import factory
from glass_desktop import Desktop, Presenter
from test_apple_agx_dcp import SignedBoard
from test_glass_desktop import NOW, options
from test_identity import invoke


class AppleDisplay(SignedBoard):
    def test_present(self):
        make = factory(self.store, self.root, self.source)
        desk = self.enterContext(Desktop(options(), 801, 518))
        direct = self.enterContext(Presenter())
        modeled = self.enterContext(Presenter(plane=make))
        for epoch, size in enumerate(((801, 518), (900, 521)), 1):
            if epoch == 2:
                previous = modeled.plane
                desk.resize(*size)
            frames = []
            for device in (direct, modeled):
                device.present(desk, lambda raw: frames.append(bytes(raw)), now=NOW, cursor=False)
            self.assertEqual(len(frames), 2)
            self.assertEqual(len(frames[0]), size[0]*size[1]*4)
            self.assertTrue(frames[0] == frames[1])
            self.assertEqual(modeled.plane.driver.panel.epoch, epoch)
            if epoch == 2:
                self.assertFalse(previous.driver.loans)
                self.assertTrue(previous.board.stopped)

    def test_capture(self):
        target = self.source.parent/"desktop.png"
        invoke("vesperglass", "--capture", target, "--size", "897x520",
               "--dcp-model", self.store, self.root, self.source)
        raw = target.read_bytes()
        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(unpack_from(">2I", raw, 16), (897, 520))
        self.assertGreater(len(raw), 10000)


if __name__ == "__main__":
    unittest.main(verbosity=2)

import unittest

from glass_render import Renderer, Scene
from glass_art import MOON, STRATA, TEAL, emblem, icon


class Mark(unittest.TestCase):
    def test_proportions(self):
        scene = Scene(512, 512, "111821")
        emblem(scene, 0, 0, 512)
        data = bytearray(512*512*4)
        with Renderer() as device:
            device.draw(scene.finish(), data)

        def inspect(x, y, expected):
            k = 4*(round(4*y)*512+round(4*x))
            self.assertEqual(data[k:k+4].hex(), expected+"ff", (x, y))

        for x, y in ((64, 6), (6, 64), (64, 122), (122, 64), (64, 26)):
            inspect(x, y, "111821" if y != 26 else STRATA)
        inspect(26, 64, STRATA)
        inspect(38, 64, MOON)
        inspect(47, 64, "111821")
        inspect(73.7, 64, MOON)
        inspect(73.7, 50, TEAL)
        for y, paint in ((76.3, STRATA), (81.6, TEAL), (86.9, STRATA)):
            inspect(60, y, paint)
        for sx in (-1, 1):
            for sy in (-1, 1):
                inspect(64+sx*34.8, 64+sy*46.4, TEAL)
                inspect(64+sx*32.01, 64+sy*42.68, MOON)

    def test_icons(self):
        scene = Scene(840, 80)
        names = ("terminal", "editor", "lumen", "xray", "layers", "copy", "close", "minimize",
                 "maximize", "check", "search", "back", "forward", "reload", "lock", "menu", "play")
        for i, name in enumerate(names):
            icon(scene, name, 40*i, 4, 32)
        for j, size in enumerate((16, 24, 32)):
            emblem(scene, 40*j, 44, size)
        self.assertEqual(scene.finish().culled, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)

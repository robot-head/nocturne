from dataclasses import replace
import unittest

from glass_views import Change, Tree, View


class Reconcile(unittest.TestCase):
    def setUp(self):
        self.tree = Tree()
        self.root = View(3, 4, 0, 1, 1, (0, 0, 50, 50))
        self.text = View(3, 5, 4, 2, 9, (0, 0, 40, 40), 300, 23)
        self.view = (self.root, self.text)
        self.assertEqual(self.tree.reconcile(self.view), 2)
        self.tree.state(3, 5, cursor=280, first=20, focus=True)

    def test_memoize(self):
        for _ in range(1000):
            self.assertEqual(self.tree.reconcile(self.view), 0)
        self.assertEqual(self.tree.reconcile((self.root, replace(self.text, revision=10))), 1)
        text = self.tree.widgets[1]
        self.assertEqual((text.cursor, text.first, text.focused, text.change),
                         (280, 20, True, Change.PAINT))
        self.tree.reconcile((self.root, replace(self.text, revision=11, length=270, count=18)))
        text = self.tree.widgets[1]
        self.assertEqual((text.cursor, text.first, text.focused, text.change),
                         (270, 17, True, Change.LAYOUT))
        self.assertEqual(self.tree.reconcile(()), 2)
        with self.assertRaises(KeyError):
            self.tree.state(3, 5, cursor=1)

    def test_mount(self):
        for bad in ((self.text,), (self.root, self.root), (self.text, self.root),
                    (self.root, replace(self.text, owner=4)), (replace(self.root, revision=0),),
                    (replace(self.root, bounds=(1, 2, 3, 1 << 16)),)):
            with self.assertRaises(ValueError):
                self.tree.reconcile(bad)
            self.assertTrue(self.tree.widgets[1].focused)
        self.tree.reconcile((replace(self.root, kind=5), self.text))
        text = self.tree.widgets[1]
        self.assertEqual((text.cursor, text.first, text.focused, text.change),
                         (0, 0, False, Change.MOUNT))

    def test_keys(self):
        extra = replace(self.text, key=15)
        self.tree.reconcile((self.root, extra, self.text))
        self.assertEqual(self.tree.widgets[2].cursor, 280)
        self.assertTrue(self.tree.widgets[2].focused)
        self.assertEqual(self.tree.widgets[2].change, Change.LAYOUT)
        self.tree.state(3, 15, cursor=5, focus=True)
        self.assertFalse(self.tree.widgets[2].focused)
        self.assertTrue(self.tree.widgets[1].focused)


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Real post, immediate notification, completion and revocation in Chorus."""
import unittest

from pod_transport import Drop, Lost, MAX_PAGES, PAGE, frame, receive, write


class Transfers(unittest.TestCase):
    def test_full_width(self):
        for count in (1, 2, MAX_PAGES):
            blob = bytes(range(256)) * (count * PAGE // 256)
            self.assertEqual(write(2**64-1, 2**56 + 17, blob), blob)

    def test_faults(self):
        pages = b"q" * PAGE
        for cut in (Drop.BEFORE_WRITE, Drop.BEFORE_PERSIST):
            with self.assertRaises(Lost) as failure:
                write(42, 7, pages, cut)
            self.assertEqual(failure.exception.cut, cut)
        self.assertEqual(write(42, 8, pages), pages)
        with self.assertRaises(ValueError):
            write(42, 9, pages, True)

    def test_wire(self):
        blob = b"x" * PAGE
        wire = frame(5, 1, blob)
        self.assertEqual(receive(5, 1, wire), blob)
        for other in (b"", wire[1:], wire[:-1], wire + b"x",
                      b"BAD!" + wire[4:], wire + blob, frame(6, 1, blob),
                      frame(5, 1 + (1 << 32), blob)):
            with self.assertRaises(ValueError):
                receive(5, 1, other)
        for group, seq, bad in ((True, 1, blob), (1, 2**64, blob), (0, 1, blob),
                                (1, 0, blob), (1, 1, blob[:-1]), (1, 1, b""),
                                (1, 1, blob * (MAX_PAGES + 1))):
            with self.assertRaises(ValueError):
                frame(group, seq, bad)


if __name__ == "__main__":
    unittest.main()

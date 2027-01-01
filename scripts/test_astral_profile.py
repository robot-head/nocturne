import unittest

from astral_profile import Profile, Realisation, engine, satisfies


class Profiles(unittest.TestCase):
    def test_full_key(self):
        key = Realisation(bytes(32), 5, 777)
        self.assertTrue(key.reusable(Realisation(bytes(32), 5, 42)))
        for bit in range(256):
            altered = (1 << bit).to_bytes(32, "little")
            self.assertFalse(key.reusable(Realisation(altered, 5, 777)))
        for bit in range(64):
            self.assertFalse(key.reusable(Realisation(bytes(32), 5 ^ (1 << bit), 777)))
            self.assertTrue(satisfies((1 << 64)-1, 1 << bit))
            self.assertFalse(satisfies((1 << bit)-1, 1 << bit))

    def test_rotate(self):
        first = Profile().switch(17)
        self.assertEqual(first, first.switch(17))
        with self.assertRaises(ValueError):
            first.rollback()
        active = first.switch(25)
        self.assertEqual(active.rollback(), Profile(17, 25, 3))
        self.assertEqual(Profile.decode(active.encode()), active)
        for row in [Profile(17, 25, 0), Profile(25, 25, 2), Profile(0, 25, 3),
                    Profile(9, 0, 8), Profile(25, 17, (1 << 64)-1)]:
            draft = bytearray(row.encode())
            self.assertFalse(engine().call("transition", draft, row.epoch, 54))
            self.assertEqual(row.encode(), draft)
        with self.assertRaises(ValueError):
            active.switch(29, expected=1)
        with self.assertRaises(ValueError):
            Profile.decode(bytes(5))
        self.assertEqual(active.rollback().rollback(), Profile(25, 17, 4))


if __name__ == "__main__":
    unittest.main(verbosity=2)

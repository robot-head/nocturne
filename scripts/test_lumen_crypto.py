"""Ephemeral keys and public provider APIs, never the user's Vault."""
from dataclasses import replace
import pickle
import unittest

from lumen_crypto import AES, SIGN, KEM, LIMIT
from lumen_frames import Loader
from lumen_origin import Denied
from wallet import Wallet


class WebCrypto(unittest.TestCase):
    def setUp(self):
        loader = Loader(Wallet())
        self.first, self.next = [loader.load(loader.direct("lumen:home"), 600) for _ in range(2)]
        for window in (self.first, self.next):
            self.addCleanup(window.close)
        self.a, self.b = self.first.crypto, self.next.crypto

    def test_lifetime(self):
        key = self.a.generate(AES)
        other = self.b.generate(AES)
        self.assertEqual(repr(key), "CryptoKey([redacted])")
        with self.assertRaises(TypeError):
            pickle.dumps(key)
        self.assertEqual(key.index, other.index)
        for invalid in (other, replace(key, index=0), replace(key, tag=b""),
                        replace(key, tag=bytes(16))):
            with self.assertRaises(Denied):
                self.a.encrypt(invalid, b"data")
        self.a.destroy(key)
        with self.assertRaises(Denied):
            self.a.encrypt(key, b"data")
        self.next.close()
        self.assertFalse(self.b._keys)
        with self.assertRaises(Denied):
            self.b.generate(AES)
        with self.assertRaises(Denied):
            self.b.encrypt(other, b"test")

    def test_symmetric(self):
        key = self.a.generate(AES)
        for plain in (b"", b"abc", bytes(range(256))*256):
            data = self.a.encrypt(key, plain, b"context")
            self.assertEqual(len(data), 28+len(plain))
            self.assertNotEqual(data, self.a.encrypt(key, plain, b"context"))
            self.assertEqual(self.a.decrypt(key, data, b"context"), plain)
            with self.assertRaises(Denied):
                self.a.decrypt(key, data)
            with self.assertRaises(Denied):
                self.a.decrypt(key, data[:-1], b"context")
        with self.assertRaises(Denied):
            self.a.export_public(key)
        with self.assertRaises(Denied):
            self.a.sign(key, plain)

    def test_signature(self):
        signer = self.a.generate(SIGN)
        raw = self.a.export_public(signer)
        self.assertEqual(len(raw), 1952)
        verifier = self.b.import_public(SIGN, raw)
        signature = self.a.sign(signer, b"hello")
        self.assertEqual(len(signature), 3309)
        self.assertTrue(self.b.verify(verifier, signature, b"hello"))
        self.assertFalse(self.b.verify(verifier, signature, b"world"))
        self.assertFalse(self.b.verify(verifier, signature[:-1], b"hello"))
        with self.assertRaises(Denied):
            self.b.sign(verifier, b"hello")
        with self.assertRaises(Denied):
            self.b.import_public(SIGN, raw[:-1])

    def test_exchange(self):
        private = self.a.generate(KEM)
        raw = self.a.export_public(private)
        self.assertEqual(len(raw), 1184)
        public = self.b.import_public(KEM, raw)
        encrypt, encapsulation = self.b.encapsulate(public)
        self.assertEqual(len(encapsulation), 1088)
        decrypt = self.a.decapsulate(private, encapsulation)
        data = self.b.encrypt(encrypt, b"hello")
        self.assertEqual(self.a.decrypt(decrypt, data), b"hello")
        with self.assertRaises(Denied):
            self.b.decapsulate(public, encapsulation)
        with self.assertRaises(Denied):
            self.a.decapsulate(private, encapsulation[:-1])
        with self.assertRaises(Denied):
            self.b.decrypt(encrypt, data)
        with self.assertRaises(Denied):
            self.a.encrypt(decrypt, b"hello")

    def test_ceiling(self):
        keys = [self.a.generate(AES) for _ in range(LIMIT)]
        with self.assertRaises(Denied):
            self.a.generate(AES)
        self.a.destroy(keys[0])
        replacement = self.a.generate(AES)
        self.assertGreater(replacement.index, keys[-1].index)


if __name__ == "__main__":
    unittest.main(verbosity=2)

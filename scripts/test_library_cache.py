import hashlib
from pathlib import Path
import tempfile
import unittest

from local_library import _compiler_digest, _identity, assets


class Cache(unittest.TestCase):
    def test_transitive_assets(self):
        from local_program import sources
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dep = root/"tools"
            (dep/"data").mkdir(parents=True)
            top, sub = root/"Loom.toml", dep/"Loom.toml"
            top.write_text('[dependencies]\n"@local/asm" = { path = "tools" }')
            sub.write_text("[package]")
            self.assertEqual(assets(root), [])
            fixture = dep/"data/switch.vasm"
            fixture.write_text("a fixture read by include_str")
            self.assertEqual(assets(dep), [fixture])
            self.assertEqual(list(sources(root)), [top, sub, fixture])

    def test_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"compiler"
            path.write_bytes(b"ABC")
            key = _identity(path.stat())
            first = _compiler_digest(path, key)
            self.assertEqual(first, hashlib.sha256(b"ABC").digest())
            before = _compiler_digest.cache_info()
            self.assertEqual(_compiler_digest(path, _identity(path.stat())), first)
            self.assertEqual(_compiler_digest.cache_info().hits, before.hits+1)
            replacement = Path(tmp)/"next"
            replacement.write_bytes(b"XYZ")
            replacement.replace(path)
            self.assertNotEqual(key, _identity(path.stat()))
            self.assertEqual(_compiler_digest(path, _identity(path.stat())), hashlib.sha256(b"XYZ").digest())
            with self.assertRaises(OSError):
                _compiler_digest(path, _identity(Path(tmp).stat()))


if __name__ == "__main__":
    unittest.main()

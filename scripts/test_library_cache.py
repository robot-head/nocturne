import hashlib
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

from local_library import _compiler_digest, _identity, assets


class Cache(unittest.TestCase):
    def test_native_inputs(self):
        from local_program import sources
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"c").mkdir()
            manifest = root/"Loom.toml"
            manifest.write_text('[package]\nobjects = ["c/entry.c"]')
            c = root/"c/entry.c"
            header = root/"c/guard.h"
            c.write_text('#include "guard.h"')
            header.write_text('#define GUARD 42')
            self.assertEqual(list(sources(root)), [manifest, c, header])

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

    @patch.dict("os.environ", VESPER_STAGE2="")
    def test_embedded_prelude_and_target(self):
        import local_program
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root/"editor.check"
            dep = root/"preludes"
            for folder in (package, dep, root/"tools"):
                folder.mkdir()
            (root/"tools"/"vesper.rev").write_text("example")
            (package/"Loom.toml").write_text('[dependencies]\n"@local/core" = {path="../preludes"}')
            (dep/"Loom.toml").write_text('[embed]\nTYPES = "../types.ves"')
            prelude = root/"types.ves"
            prelude.write_text("type A")
            calls = []
            def compile_worker(argv, **kwargs):
                calls.append(argv)
                Path(argv[-1]).write_text(prelude.read_text())
            with patch.object(local_program, "ROOT", root), \
                 patch.object(local_program, "VESPER", sys.executable), \
                 patch.object(local_program.subprocess, "run", side_effect=compile_worker):
                a = local_program.build(package.name, component=True)
                b = local_program.build(package.name)
                self.assertEqual(a, local_program.build(package.name, component=True))
                prelude.write_text("type B")
                c = local_program.build(package.name, component=True)
                self.assertEqual(len({a, b, c}), 3)
                self.assertEqual((a.read_text(), c.read_text()), ("type A", "type B"))
                self.assertEqual(len(calls), 3)
                self.assertIn("wasm32-wasip2", calls[0])
                self.assertNotIn("--target", calls[1])

    @patch.dict("os.environ", VESPER_STAGE2="")
    def test_receipt_exporter_uses_cli(self):
        import receipt_tools
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            tree = work/"checkout"
            tree.mkdir()
            target = work/"producer.wasm"
            with patch.object(receipt_tools, "VESPER", sys.executable), \
                 patch.object(receipt_tools.subprocess, "run") as run:
                with self.assertRaisesRegex(ValueError, "receipt exporter"):
                    receipt_tools.build_exporter(tree, work)
                run.reset_mock()
                run.side_effect = lambda cmd, **kw: Path(cmd[-1]).write_bytes(b"component")
                self.assertEqual(receipt_tools.build_exporter(tree, work), target)
                run.assert_called_once_with([Path(sys.executable).resolve(), "build",
                                             tree/receipt_tools.AUDIT, "--target", "wasm32-wasip2",
                                             "--simple", "-o", target],
                                            cwd=tree, check=True, timeout=14400)

    def test_stage2_component(self):
        import local_program
        import receipt_tools
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"tools").mkdir()
            (root/"tools/vesper.rev").write_text("example")
            (root/"tools/receipt-stage2.sha256").write_text(hashlib.sha256(b"ok").hexdigest())
            (root/"unit").mkdir()
            (root/"unit/Loom.toml").write_text("[package]")
            compiler = root/"compiler.wasm"
            compiler.write_bytes(b"ok")

            def compile_component(cwd, blob, pkg, dest, *, upstream_tree):
                self.assertEqual((cwd, blob, pkg, upstream_tree),
                                 (root, compiler, Path("unit"), root/"src"))
                dest.write_bytes(b"component")

            with patch.dict("os.environ", VESPER_STAGE2=str(compiler)), \
                 patch.object(local_program, "ROOT", root), \
                 patch.object(receipt_tools, "ROOT", root), \
                 patch.object(receipt_tools, "upstream", return_value=root/"src"), \
                 patch.object(receipt_tools, "stage", side_effect=compile_component) as stage:
                path = local_program.build("unit", component=True)
                self.assertEqual(path.read_bytes(), b"component")
                self.assertEqual(local_program.build("unit", component=True), path)
                self.assertEqual(stage.call_count, 1)
                compiler.write_bytes(b"no")
                with self.assertRaisesRegex(ValueError, "digest mismatch"):
                    local_program.build("unit", component=True)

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

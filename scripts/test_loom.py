"""Exercise the real offline solver, locked mode, and source-to-snapshot binding."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from loom import ROOT, Workspace, materialize, verify_bom


def create(folder, capabilities=(), dep=None):
    (folder/"src").mkdir(parents=True, exist_ok=True)
    header = f"""[package]
name = "@nocturne/{folder.name}"
version = "0.1.0"
edition = "2026"
capability_ceiling = {json.dumps(capabilities)}
"""
    if dep:
        header += f"""
[dependencies]
"@nocturne/{dep}" = {{ version = "^0.1", path = "../{dep}" }}
"""
    (folder/"Loom.toml").write_text(header)
    (folder/"src/lib.ves").write_text("pub fn value() -> u64 { 42 }\n")


class Catalog(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        (self.root/"tools").mkdir()
        (self.root/"tools/vesper.rev").write_bytes((ROOT/"tools/vesper.rev").read_bytes())
        (self.root/"build").mkdir()
        (self.root/"build/vesper").symlink_to((ROOT/"build/vesper").resolve())
        self.base, self.consumer = self.root/"base", self.root/"consumer"
        create(self.base, ["Alloc"])
        create(self.consumer, ["Alloc"], "base")

    def test_native_object(self):
        source = self.base/"adapter.c"
        source.write_text("int adapter(void) { return 1; }")
        manifest = self.base/"Loom.toml"
        before = manifest.read_text()
        native = 'objects = ["adapter.c"]\n'
        manifest.write_text(before+native)
        with self.assertRaisesRegex(ValueError, "ungranted native source"):
            Workspace(self.root)
        grant = before.replace('capability_ceiling = ["Alloc"]', 'capability_ceiling = ["Ffi[Test]"]')
        manifest.write_text(grant+native)
        old = Workspace(self.root).inventory()
        source.write_text("int adapter(void) { return 2; }")
        self.assertNotEqual(old, Workspace(self.root).inventory())
        manifest.write_text(grant+native.replace("adapter.c", "../base/adapter.c"))
        with self.assertRaisesRegex(ValueError, "invalid native source"):
            Workspace(self.root)

    def test_path_and_name(self):
        path = self.consumer/"Loom.toml"
        original = path.read_text()
        for before, after in (("@nocturne/base", "@nocturne/other"), ("^0.1", "^2.1"),
                              ("../base", str(self.base))):
            path.write_text(original.replace(before, after))
            with self.assertRaises(ValueError):
                Workspace(self.root)
        path.write_text(original)
        create(self.base, ["Alloc"], "consumer")
        with self.assertRaisesRegex(ValueError, "cycle"):
            Workspace(self.root)

    def test_authority(self):
        create(self.root/"nucleus", ["Alloc"])
        with self.assertRaisesRegex(ValueError, "empty ceiling"):
            Workspace(self.root)
        create(self.root/"nucleus")
        with (self.base/"Loom.toml").open("a") as f:
            f.write('\n[vsys.board]\npath = "board.vsys"\n')
        (self.base/"board.vsys").write_text('sys module board capability Board;\n')
        with self.assertRaisesRegex(ValueError, "ungranted"):
            Workspace(self.root)

    def test_consumer_ceiling(self):
        create(self.root/"nucleus")
        sandbox = self.root/"nucleus/tests"
        sandbox.mkdir()
        (sandbox/"Anvil.toml").write_text('[test-sandbox]\ntest_capability_ceiling = ["Alloc"]\n')
        with self.assertRaisesRegex(ValueError, "empty sandbox"):
            Workspace(self.root)

    def test_bindings(self):
        data = self.base/"src"
        paths = [data/"lib.ves", data/"local.vpkg", data/"lib.a", data/"input.vsys"]
        for path in paths:
            path.write_bytes(b"one")
        first = Workspace(self.root)
        inventory = first.inventory()
        original = first.distribution(inventory)
        for path in paths:
            path.write_bytes(b"two")
            changed = first.inventory()
            self.assertNotEqual(first.distribution(changed), original)
            path.write_bytes(b"one")
        (data/"link.ves").symlink_to(data/"lib.ves")
        with self.assertRaisesRegex(ValueError, "nonregular"):
            Workspace(self.root)

    def test_locked(self):
        result = materialize(self.root, write=True)
        self.assertEqual(result["packages"], 3)
        self.assertEqual(materialize(self.root), result)
        file = self.root/"Loom.lock"
        lock = file.read_bytes()
        self.assertIn(result["blake3"].encode(), lock)
        (self.base/"src/lib.ves").write_text("pub fn value() -> u64 { 76 }\n")
        with self.assertRaisesRegex(ValueError, "stale"):
            materialize(self.root)
        self.assertEqual(file.read_bytes(), lock)
        updated = materialize(self.root, write=True, baseline=file)
        self.assertNotEqual(updated["blake3"], result["blake3"])
        changed = file.read_bytes()
        self.assertNotEqual(changed, lock)
        file.write_bytes(lock)
        with self.assertRaises(ValueError):
            materialize(self.root)
        self.assertEqual(file.read_bytes(), lock)
        file.write_bytes(changed)
        create(self.base, ["Alloc", "Fail"])
        with self.assertRaisesRegex(ValueError, "capability_escalation"):
            materialize(self.root, write=True, baseline=file)
        self.assertEqual(file.read_bytes(), changed)

    def test_hidden_grant(self):
        create(self.consumer, [], "base")
        materialize(self.root, write=True)
        file = self.root/"Loom.lock"
        previous = file.read_bytes()
        create(self.consumer, ["Alloc"], "base")
        with self.assertRaisesRegex(ValueError, "capability_escalation in source"):
            materialize(self.root, write=True, baseline=file)
        self.assertEqual(previous, file.read_bytes())
        data = self.root/"Loom.sources"
        data.write_bytes(data.read_bytes()+b"\n")
        with self.assertRaisesRegex(ValueError, "bad baseline"):
            materialize(self.root, write=True, baseline=file)

    def test_dependency_grant(self):
        materialize(self.root, write=True)
        file = self.root/"Loom.lock"
        original = file.read_bytes()
        create(self.root/"new", ["Fail"])
        create(self.consumer, ["Alloc"], "new")
        with self.assertRaisesRegex(ValueError, "capability_escalation"):
            materialize(self.root, write=True, baseline=file)
        self.assertEqual(original, file.read_bytes())

    def test_bom(self):
        bom = self.root/"inventory.cdx.json"
        materialize(self.root, write=True, sbom=bom)
        document = json.loads(bom.read_bytes())
        snapshot = json.loads((self.root/"Loom.lock").read_bytes())
        manifest = (self.root/"Loom.toml").read_bytes()
        entries = Workspace(self.root).verify_selection(snapshot, manifest)
        verify_bom(document, entries)
        edge = next(row for row in document["dependencies"] if row["dependsOn"])
        edge["dependsOn"].clear()
        with self.assertRaisesRegex(ValueError, "SBOM does not match"):
            verify_bom(document, entries)
        entries["@nocturne/consumer"]["dependencies"]["@nocturne/base"]["effects"] = []
        with self.assertRaisesRegex(ValueError, "unexpected dependency grant"):
            Workspace(self.root).verify_selection(snapshot, manifest)


if __name__ == "__main__":
    unittest.main(verbosity=2)

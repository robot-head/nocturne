from dataclasses import replace
import json
import unittest

from astral_manifest import (ALL_CAPS, BITS, caps, closure, interval, load, mask, version)
from castore import Archive, encode
from castore_hash import digest


def source(label, ceiling=(), *, kind="data", config="", deps="", lock="", payload=()):
    manifest = f"""[package]
name = "@os/{label}"
version = "0.1.2"
edition = "2026"
capability_ceiling = {json.dumps(ceiling)}
[astral]
kind = "{kind}"
{config}
{deps}
"""
    return [("Loom.toml", 1, manifest.encode()), ("Loom.lock", 1, ("format = 1\n"+lock).encode()),
            *payload]


def tree(*args, **kwargs):
    return Archive(encode(source(*args, **kwargs)))


def require(label, grant=(), *, optional=False):
    suffix = 'optional = true\ninterface = "OptionalInput"\n' if optional else ""
    return (f'[dependencies."@os/{label}"]\nversion = "^0.1"\n'
            f'grant = {json.dumps(grant)}\n'+suffix)


def pinned(label, target, version="0.1.2"):
    return (f'[dependencies."@os/{label}"]\nversion = "{version}"\n'
            f'root = "{target.root.hex()}"\n')


class Manifests(unittest.TestCase):
    def test_ranges(self):
        self.assertEqual(interval("^1.3"), (version("1.3.0"), version("2.0.0")))
        self.assertEqual(interval("~1.3.4"), (version("1.3.4"), version("1.4.0")))
        self.assertEqual(interval("^0.3.4"), (version("0.3.4"), version("0.4.0")))
        self.assertEqual(interval("^0.0.4"), (4, 5))
        self.assertEqual(interval("0.0.0"), (0, 1))
        for bad in ("2097152.0.0", "-1.0.0", "0", "1.02.0", "1.2.3-rc1", "*", ">5", 1):
            with self.assertRaises(ValueError):
                interval(bad)
        self.assertEqual(mask(list(caps(ALL_CAPS))), ALL_CAPS)
        for bad in (["Ambient"], ["Isa", "Isa"], [12], "Pulse", {"bogus": "unknown"}):
            with self.assertRaises(ValueError):
                mask(bad)

    def test_pins(self):
        leaf = load(tree("base", ["Isa"]))
        lib = load(tree("codec", ["Isa", "Pulse"], deps=require("base", ["Isa"]),
                        lock=pinned("base", leaf)))
        system = load(tree("system", ["Isa", "Pulse"], kind="system",
                           deps=(require("base", ["Isa"])+require("codec", ["Isa", "Pulse"])+
                                 require("unused", ["KeyBroker"], optional=True)),
                           lock=pinned("codec", lib)+pinned("base", leaf)))
        rows = {r.root: r for r in (leaf, lib, system)}
        loaded = []
        result = closure(system.root, lambda key: (loaded.append(key), rows[key])[1], ALL_CAPS)
        self.assertEqual(result, (leaf, lib, system))
        self.assertEqual(len(loaded), 3)
        self.assertEqual(system.stubs[0].interface, "OptionalInput")
        self.assertEqual(system.stubs[0].mask, 0)
        with self.assertRaises(PermissionError):
            system.stubs[0].invoke()
        with self.assertRaises(ValueError):
            closure(system.root, rows.get, BITS["Isa"])
        rows[leaf.root] = replace(leaf, edges=system.edges)
        with self.assertRaises(ValueError):
            closure(system.root, rows.get, ALL_CAPS)
        rows[leaf.root] = replace(leaf, name="@os/codec")
        with self.assertRaises(ValueError):
            closure(system.root, rows.get, ALL_CAPS)
        rows[leaf.root] = replace(leaf, version=version("0.1.3"))
        with self.assertRaises(ValueError):
            closure(system.root, rows.get, ALL_CAPS)
        rows[leaf.root] = replace(leaf, name="@os/fake")
        with self.assertRaises(ValueError):
            closure(system.root, rows.get, ALL_CAPS)

    def test_declarative_only(self):
        leaf = load(tree("base", ["Isa"]))
        for kwargs in (dict(config='postinstall = "hook"'), dict(kind="mystery"),
                       dict(deps=require("base")), dict(lock=pinned("base", leaf)),
                       dict(config='features = ["@os/missing"]'),
                       dict(deps=require("base", ["Isa"]), lock=pinned("base", leaf)),
                       dict(deps=require("base"), lock=pinned("base", leaf, "0.2.0")),
                       dict(payload=[("program", 5, b"exe")]), dict(config="startup = [0]"),
                       dict(kind="driver"), dict(kind="xdp")):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                load(tree("test", **kwargs))
        bad = source("test")
        path, mode, content = bad[0]
        with self.assertRaises(ValueError):
            load(Archive(encode([(path, mode, content.replace(b"capability_ceiling = []", b"")), bad[1]])))
        with self.assertRaises(ValueError):
            load(tree("test", ["Isa"]), policy=0)

    def test_privileged(self):
        blob = b"policy input"
        identity = digest(blob).hex()
        lock = f'[files]\nrule = "{identity}"\n[proof]\nmodel="clock"\ntext="{identity}"'
        config = 'slot="SchedPolicy"\nentry="rule"\nstartup=[0]'
        good = tree("clock", ["SchedPolicy"], kind="graft", config=config,
                    lock=lock, payload=[("rule", 1, blob)])
        item = load(good)
        item.verify_files(good)
        with self.assertRaises(ValueError):
            item.verify_files(tree("other", payload=[("rule", 1, b"changed")]))
        for label, settings in [((), config), (["SchedPolicy"], config.replace("[0]", "[1]")),
                                (["SchedPolicy"], config.replace("[0]", "[0,0]"))]:
            with self.assertRaises(ValueError):
                load(tree("clock", label, kind="graft", config=settings,
                          lock=lock, payload=[("rule", 1, blob)]))


if __name__ == "__main__":
    unittest.main(verbosity=2)

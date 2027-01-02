"""Test parser boundaries including target-specific CliTool implementations."""
from pathlib import Path
import sys
import unittest

from local_library import load
from prism_schema import (CliDiag, ENTRY, MAX_WORD, ROOT, SLOT, TOOLS, Value, catalogue, parser)


def packet(name, value, tag=1, offset=40):
    key = name.encode()
    raw = value.encode()
    return ENTRY.pack(offset, len(key), tag, len(raw))+key+raw


def valid_arguments(tool, numbers=None):
    example = b""
    for param in tool.params:
        key = "" if param.position else param.flag
        value, tag = "text", 1
        if param.type == "bool":
            value, tag = "", 0
        elif param.type == "SecretToken":
            tag = 2
        elif param.bounds:
            value = str((numbers or {}).get(param.name, param.bounds[2]))
        example += packet(key, value, tag)
    return example


def boundary_packets(tool):
    """Keep every other field valid so the chosen bound decides the result."""
    for param in tool.params:
        if param.bounds:
            _, lo, hi = param.bounds
            for value in (lo - 1, lo, hi, hi + 1):
                yield valid_arguments(tool, {param.name: value}), lo <= value <= hi


def replay(directory):
    """Build an ordinary package importing all 24 original Loom targets."""
    dest = Path(directory)/"replay"
    (dest / "src").mkdir(parents=True, exist_ok=True)
    manifest = ['[package]', 'name = "@nocturne/prism-replay"', 'version = "0.1.0"',
                'edition = "2026"', 'capability_ceiling = []', '[dependencies]']
    imports, body = [], ["fn main() -> i64 {"]
    for i, tool in enumerate(TOOLS.values()):
        pkg = "@nocturne/prism-"+tool.name
        manifest.append(f'"{pkg}" = {{ version = "^0.1", path = "../{tool.name}" }}')
        imports.append(f"use {pkg}::validate as validate_{i};")
        data = valid_arguments(tool)
        size = len(data)
        body.extend([f"    let p{i}: [u8; {size}] = [{', '.join(map(str, data))}];",
                     f"    if validate_{i}(in p{i}[0..{size}]) != 0",
                     f"        || validate_{i}(in p{i}[0..{size-1}]) == 0 {{return {i};}}"])
    body.extend(["    42", "}"])
    (dest/"Loom.toml").write_text("\n".join(manifest)+"\n")
    (dest/"src/lib.ves").write_text("\n".join(imports+body)+"\n")


def check_targets(directory):
    for tool in TOOLS.values():
        output = Path(directory)/tool.name
        validator = load(output.resolve(), "stage", {"validate": ("bytes",)},
                         ("prism", "services/wallet"))
        example = valid_arguments(tool)
        failures = {}
        for data in (example, b"", example[:-1], example+example,
                     packet("unknown", "0"), packet("threads", "257")):
            actual = validator.call("validate", data)
            slots = bytearray(SLOT.size*len(tool.params))
            expected = parser().call("parse_flags", tool.schema, data, slots)
            if expected != actual or data == example and actual:
                failures[data] = (expected, actual)
        for data, valid in boundary_packets(tool):
            actual = validator.call("validate", data)
            slots = bytearray(SLOT.size*len(tool.params))
            expected = parser().call("parse_flags", tool.schema, data, slots)
            if expected != actual or (actual == 0) != valid:
                failures[data] = (expected, actual, valid)
        if failures:
            raise AssertionError((tool.name, failures))
        print("checked", tool.name, flush=True)


class Parse(unittest.TestCase):
    def test_refinements(self):
        source = (ROOT / "prism/src/args.ves").read_text()
        for old, new in (("value: ThreadCapValue", "value: u16"),
                         ("value: WidthValue", "value: LengthValue"),
                         ("n <= 256", "n <= 65536")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                catalogue(source.replace(old, new))

    def test_schema(self):
        self.assertEqual(len(TOOLS), 24)
        for tool in TOOLS.values():
            for flag in tool.flags:
                self.assertIn(flag, tool.usage())
        self.assertEqual(int(TOOLS["vscan"].rights), 0)
        self.assertIn("1..256", TOOLS["vscan"].usage())

    def test_flags(self):
        scan = TOOLS["vscan"]
        for text in ("1", "256"):
            self.assertEqual(scan.parse([("--threads", Value(text), 10)]), {"threads": int(text)})
        for text in ("0", "257", "-1", "+12", "1000", "3x", "1"*40, ""):
            with self.assertRaises(CliDiag) as e:
                scan.parse([("--threads", Value(text), 900)])
            self.assertEqual((e.exception.code, e.exception.at), ("E1599", 900))
        self.assertEqual(TOOLS["vrel"].parse([("--gt", Value(str(MAX_WORD)), 0)]), {"gt": MAX_WORD})
        with self.assertRaises(CliDiag):
            TOOLS["vrel"].parse([("--gt", Value(str(MAX_WORD+1)), 0)])
        self.assertEqual(scan.parse([(None, Value("--metrics"), 0)]), {"arg_needle": "--metrics"})
        for records in ([("--threads", None, 0)], [("--metrics", Value("no"), 0)],
                        [("--metrics", None, 3)]*2, [("--fake", None, 1)],
                        [(None, Value("arg"), 2), ("--metrics", None, 8)]):
            with self.assertRaises(CliDiag):
                scan.parse(records)

    def test_paths(self):
        remove = TOOLS["unlink"]
        for path in ("/root", "", ".", "..", "./", "a/../b", "a//b", "a\x00b"):
            with self.assertRaises(CliDiag) as e:
                remove.parse([(None, Value(path), 11)])
            self.assertEqual(e.exception.code, "E_PATH")
        self.assertEqual(remove.parse([(None, Value("-rf"), 8)]), {"arg_name": "-rf"})
        glob = Value("-*", glob=True)
        self.assertEqual(remove.parse([(None, glob, 11)]), {"arg_name": glob})
        with self.assertRaises(CliDiag):
            TOOLS["lsd"].parse([(None, glob, 11)])

    def test_secrets(self):
        text = "local-test-credential"
        hidden = Value(text, secret=True)
        result = TOOLS["fetch"].parse([("--token", hidden, 10), (None, Value("x"), 20)])
        self.assertIs(result["token"], hidden)
        self.assertNotIn(text, repr(result))
        for key, value in (("--token", Value(text)), (None, hidden)):
            with self.assertRaises(CliDiag) as e:
                TOOLS["fetch"].parse([(key, value, 10)])
            self.assertNotIn(text, str(e.exception.row()))
            self.assertEqual(e.exception.row()["capability"], "Redacted")

    def test_truncated(self):
        scan = TOOLS["vscan"]
        data = packet("threads", "127")
        for end in range(1, len(data)):
            err = parser().call("parse_flags", scan.schema, data[:end], bytearray(48))
            self.assertEqual(err >> 32, 1)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--replay":
        replay(sys.argv[2])
    elif len(sys.argv) == 2:
        check_targets(sys.argv[1])
    else:
        unittest.main(verbosity=2)

"""Coordinates, incremental reuse and the read-only command surface."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from atelier_lense import Lense, describe, message
from chronicle import ADDRESS, Op, Record
from rv64 import ROOT
from sumtree import SumTree
from test_atelier_completion import CONSUME

INC = "pub fn inc(n: u8) -> u8 ensures result > n { n + 1 }"
PREFIX = "// L’été 🌒\nfn one() -> u8 { 1 }\n"


class Views(unittest.TestCase):
    def test_moved(self):
        s = PREFIX+INC
        lens = Lense()
        tree = SumTree.from_text(s)
        mod = lens.publish(tree)
        offset = s.encode().index(b"n +")
        before = lens.at(offset)
        report = before.report()
        finding = next(goal for goal in report["goals"] if goal["label"] == "result defined")
        self.assertEqual(finding["bindings"], (("n", 255),))
        self.assertEqual(finding["span"]["start"], offset)
        self.assertEqual(describe(mod)["declarations"][1]["name"], "inc")
        tree = tree.splice(s.index("{ 1 }")+2, 1, "100")
        changed = lens.publish(tree)
        self.assertTrue(changed.regional)
        self.assertEqual(lens.at(offset+2).interval.at, before.interval.at+2)
        self.assertEqual(lens.goals.computations, 1)
        self.assertIs(lens.at(offset+2).view, before.view)
        other = lens.publish(SumTree.from_text(tree.text().replace("🌒", "🌓")))
        self.assertEqual(other.rope.text(), tree.text().replace("🌒", "🌓"))
        self.assertIsNone(lens.at(0))
        with self.assertRaises(ValueError):
            lens.at(-1)

    def test_mode(self):
        lens = Lense()
        source = PREFIX+CONSUME
        lens.publish(SumTree.from_text(source))
        hole, = list(lens.named_holes())
        place = source.encode().index(b"?close")
        self.assertEqual(hole["delta"], ["f"])
        self.assertEqual(hole["span"]["start"], place)
        report = lens.at(place).report()
        self.assertEqual(report["holes"][0]["expected"], "u64")
        self.assertEqual(report["lanes"][0]["modes"], ("linear",))
        self.assertEqual(json.loads(message(report))["span"]["start"], report["span"]["start"])
        updated = source.replace("?close", "consume(sink f)")
        lens.publish(SumTree.from_text(updated))
        self.assertEqual(tuple(lens.named_holes()), ())
        self.assertIsNotNone(lens.at(place).view.lanes[0].used)


class Commands(unittest.TestCase):
    def invoke(self, *args, source="", status=0):
        done = subprocess.run([ROOT/"bin/atelier", *args], input=source.encode(), capture_output=True)
        self.assertEqual(done.returncode, status, done.stderr[-600:])
        if status:
            self.assertFalse(done.stdout)
            return
        return json.loads(done.stdout)

    def test_cli(self):
        source = PREFIX+CONSUME
        report = self.invoke("scan", "-", source=source)
        self.assertEqual(report["bytes"], len(source.encode()))
        hole, = self.invoke("holes", "-", source=source)["holes"]
        found = self.invoke("lense", "-", "--at", str(hole["span"]["start"]), source=source)
        self.assertEqual(found["selection"]["holes"][0]["name"], "close")
        self.invoke("lense", "-", "--at", "1", source="é", status=1)

    def test_trace(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        record = Record(INC.encode())
        record.call(Op.WRITE, 3, 7, ADDRESS.pack(10)+b"ok", bytes)
        payload, root = record.seal()
        (folder/"trace").write_bytes(payload)
        args = ("chronicle", "-", folder/"trace", "--root", root.hex(), "--address", "10", "--length", "2")
        self.assertEqual(self.invoke(*args, source=INC)["memory"], b"ok".hex())
        self.invoke(*args, source=INC+"x", status=1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

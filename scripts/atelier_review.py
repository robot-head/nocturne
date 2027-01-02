"""Stage declarative, byte-addressed edits in one Oxbow semisolate."""
from dataclasses import dataclass
import itertools
import json
import re

from blake3 import blake3

from astral_manifest import check, fields, root_bytes
from atelier_extension import Region
from oxbow import MAX_FILE
from semisolate import Layer
from sumtree import SumTree
from wallet import RO, RW, Right, relative

MAX_PLAN = 256 << 10
MAX_EDITS = 128
MAX_TESTS = 16
_requests = itertools.count(1)


def unique(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs), "duplicate edit field")
    return obj


def parse(raw):
    check(type(raw) is bytes and 0 < len(raw) <= MAX_PLAN, "invalid plan size")
    try:
        plan = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    except RecursionError as exc:
        raise ValueError("plan too deep") from exc
    fields(plan, ("format", "files"))
    check(type(plan["format"]) is int and plan["format"] == 1)
    files = plan["files"]
    check(type(files) is list and 0 < len(files) <= 24, "expected 1 to 24 files")
    return files


@dataclass(frozen=True, slots=True)
class Hunk:
    start: int
    end: int
    line: int
    removed: str
    added: str


@dataclass(frozen=True, slots=True)
class File:
    name: str
    create: bool
    source: SumTree
    result: SumTree
    hunks: tuple[Hunk, ...]
    tests: tuple[str, ...]


def stage(item, wallet, seen, budget):
    fields(item, ("path", "before", "edits"), ("tests",))
    path = item["path"]
    check(type(path) is str and path and len(path) <= 512)
    name = relative(path)
    check(name == path.encode() and name not in seen, "duplicate or noncanonical path")
    seen.add(name)
    prior = None
    if item["before"] is not None:
        prior = wallet.read_version(name)
        check(blake3(prior.data).digest() == root_bytes(item["before"]), "stale base file")
    src = prior.data if prior else b""
    tree = SumTree.from_chunks((src,))
    edits = item["edits"]
    check(type(edits) is list and 0 < len(edits) <= budget[0], "invalid edit count")
    budget[0] -= len(edits)
    cases = item.get("tests", [])
    check(type(cases) is list and len(cases) <= budget[1], "invalid test count")
    check(all(type(n) is str and re.fullmatch(r"test_[a-zA-Z0-9_]{1,123}", n) for n in cases))
    check(len(set(cases)) == len(cases) and (not cases or path.endswith(".ves")))
    budget[1] -= len(cases)
    points, hunks = [], []
    for edit in edits:
        fields(edit, ("start", "end", "text"))
        selected = Region(tree, edit["start"], edit["end"])
        lo, hi = selected.bounds()
        if hunks:
            check(hunks[-1].start < selected.start and hunks[-1].end <= selected.start,
                  "edits must be ordered and disjoint")
        text = edit["text"]
        check(type(text) is str and len(text.encode()) <= MAX_FILE, "invalid edit text")
        old = tree.text(lo, hi)
        check(text != old, "empty change")
        points.append((lo, hi-lo, text))
        hunks.append(Hunk(selected.start, selected.end, tree.position(lo).line+1, old, text))
    changed = tree.replace_many(points)
    check(changed.summary.size <= MAX_FILE, "edited file exceeds Oxbow limit")
    data = b"".join(changed.parts())
    check(src != data, "no change to file")
    wallet.save(name, data, prior)
    return File(path, prior is None, tree, changed, tuple(hunks), tuple(cases))


@dataclass(frozen=True, slots=True)
class Action:
    request: int
    root: str
    generation: int
    count: int
    required: Right


class Staged:
    """A proposal owns the frozen parent until approval or cancellation."""

    def bind(self, grant, raw, count, *, label=b"Review"):
        base = grant._cwd
        self.directory = base.path.decode("utf-8", "surrogateescape")
        generation = self._layer._base.generation
        tag = blake3(b"Nocturne/"+label+b"/1\0")
        for value in (base.image.volume, base.inode, generation):
            tag.update(value.to_bytes(8, "little"))
        tag.update(raw)
        self.action = Action(next(_requests), tag.hexdigest(), generation, count, grant.rights)

    def approve(self, seat, focus, shown):
        """Called by the trusted X-Ray presenter after showing every page."""
        if (not self.passed or not self.action or shown != self.action or not seat.xray
                or not seat.preview(focus, shown) or not seat.physical_review(focus, self.action)):
            raise PermissionError("workspace approval denied")
        self.action = None
        try:
            return self._layer.commit()
        finally:
            self.close()

    def close(self):
        self.action = None
        self._layer.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class Review(Staged):
    """The supervisor owns the layer. A guest can only submit an immutable plan."""

    def destination(self, name):
        return next((f.name for f in self.files if relative(f.name) == name), None)

    def __init__(self, wallet, raw, *, run=None):
        files = parse(raw)
        required = RO | Right.TRUNCATE
        if any(type(f) is dict and f.get("before") is None for f in files):
            required |= Right.CREATE
        grant = wallet.project(required, RW, required)
        base = grant._cwd
        self._layer = Layer(base.image)
        try:
            draft = self._layer.delegate(grant)
            seen, budget = set(), [MAX_EDITS, MAX_TESTS]
            self.files = tuple(stage(row, draft, seen, budget) for row in files)
            check(len(self._layer.diff()) == len(self.files), "ambiguous file targets")
            self.tests = ()
            if budget[1] != MAX_TESTS:
                if run is None:
                    from atelier_unit import unit
                    run = unit().test
                self.tests = tuple((file.name, name, run(draft.read(file.name), name))
                                   for file in self.files for name in file.tests)
            self.passed = all(t.passed for _, _, t in self.tests)
            self.bind(grant, raw, len(self.files))
        except BaseException:
            self.close()
            raise

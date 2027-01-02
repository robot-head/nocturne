"""Schema-bound view preferences. A lens owns no record, path or wallet."""
from dataclasses import dataclass
import os
from pathlib import Path
import stat
from struct import Struct
from tempfile import NamedTemporaryFile

from glass_manager import mason

MAGIC = b"NML1"
ENTRY = Struct("<QI")
LIMIT = 256
LAYOUTS = ("Columns", "Grid", "Lineage", "Plot")
DETAILS = ("Inline", "Split right", "Split below", "Canvas")


def inspect(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 4+ENTRY.size*LIMIT:
            raise ValueError("invalid lens file")
        return f.read(5+ENTRY.size*LIMIT)


def decode(data):
    if data is None:
        return {}
    if (not data.startswith(MAGIC) or (len(data)-4) % ENTRY.size
            or len(data) > 4+ENTRY.size*LIMIT):
        raise ValueError("invalid lens header")
    result = {}
    for schema, shape in ENTRY.iter_unpack(data[4:]):
        if not schema or schema in result or shape >> 20 or not shape & 65535:
            raise ValueError("invalid lens entry")
        result[schema] = shape
    return result


class Preferences:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.prior = inspect(self.path) if self.path else None
        self.shapes = decode(self.prior)

    def save(self, schema, shape):
        next_shapes = {**self.shapes, schema: shape}
        if len(next_shapes) > LIMIT:
            raise ValueError("lens file is full")
        if self.path:
            blob = MAGIC+b"".join(ENTRY.pack(k, v) for k, v in sorted(next_shapes.items()))
            with NamedTemporaryFile(dir=self.path.parent, delete=False) as draft:
                try:
                    draft.write(blob)
                    draft.flush()
                    os.fsync(draft.fileno())
                    if self.prior is None:
                        os.link(draft.name, self.path)
                    else:
                        if inspect(self.path) != self.prior:
                            raise OSError("lens file changed, reopen the desktop")
                        os.replace(draft.name, self.path)
                finally:
                    Path(draft.name).unlink(missing_ok=True)
            self.prior = blob
        self.shapes = next_shapes


@dataclass(frozen=True, slots=True)
class Setting:
    label: str
    active: bool
    mode: int
    detail: int
    toggle: int = 0


class Lens:
    def __init__(self, preferences, layout, *, required, modes=15, details=15, default=0):
        self.preferences, self.layout = preferences, layout
        count = len(layout.names)
        if (not 1 <= count <= 16 or not 0 < required < 1 << count
                or not 0 < modes <= 15 or not 0 < details <= 15):
            raise ValueError("unsupported lens contract")
        self.schema = layout.schema
        self.required, self.modes, self.details = required, modes, details
        mask = (1 << count)-1
        self.contract = mask | required << 16 | modes << 32 | details << 36
        initial = mask | default << 16
        self.shape = preferences.shapes.get(self.schema, initial)
        # A stricter contract may be installed without a schema change.
        # Drop the old projection before the first paint if it no longer fits.
        if not self._next(self.mode, self.detail, 0):
            self.shape = initial
            if not self._next(self.mode, self.detail, 0):
                raise ValueError("default lens is not admissible")

    @property
    def wire(self):
        return self.layout.schema, self.contract, self.schema, self.shape

    @property
    def mode(self):
        return self.shape >> 16 & 3

    @property
    def detail(self):
        return self.shape >> 18 & 3

    @property
    def mask(self):
        return self.shape & 65535

    @property
    def columns(self):
        return tuple(n for i, n in enumerate(self.layout.names) if self.mask >> i & 1)

    def _next(self, mode, detail, toggle):
        if not (0 <= mode < 4 and 0 <= detail < 4 and 0 <= toggle <= 65535):
            return 0
        change = toggle | mode << 16 | detail << 18
        return mason().call("reshape", *self.wire, change)

    def reshape(self, mode, detail, toggle=0):
        result = self._next(mode, detail, toggle)
        if not result:
            raise ValueError("the view must preserve its source schema and required fields")
        self.preferences.save(self.schema, result)
        self.shape = result

    def settings(self):
        for i, name in enumerate(LAYOUTS):
            if self.modes >> i & 1:
                yield Setting("Layout   /   "+name, self.mode == i, i, self.detail)
        for i, name in enumerate(DETAILS):
            if self.details >> i & 1:
                yield Setting("Detail   /   "+name, self.detail == i, self.mode, i)
        for i, name in enumerate(self.layout.names):
            if not self.required >> i & 1:
                yield Setting("Field   /   "+name, bool(self.mask >> i & 1),
                              self.mode, self.detail, 1 << i)

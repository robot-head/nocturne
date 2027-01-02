"""Local-first command history. Retain verified shape and discard every user value."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile

from prism_schema import TOOLS
from vesh_plan import DISPOSITION, LAYER_COMMANDS, Spawn, Transaction
from vesh_syntax import Kind
from workspace import CAPACITY, Workspace

DOMAIN = b"VESH1"
EDGES = {Kind.ROW: "|>", Kind.TILE: "|>>", Kind.LEGACY: "|~>", Kind.DIAG: "!>"}
REDACTED = "<Redacted>"
GRANT = "[@Redacted]"
VOCABULARY = frozenset({
    *TOOLS, *DISPOSITION, *LAYER_COMMANDS, *EDGES.values(), REDACTED, GRANT,
    "sysinfo", "help", "exit", "history", "fork", "join", "concat", "pair", "spawn", "crucible",
    "within", "on_fail", "--stack", "--preview", "--json", "=", "{", "}", ";", ",",
    "<", ">", ">>", *(key for tool in TOOLS.values() for key in tool.flags),
})


def validate(data):
    # Validate imports as well as locally created atoms. History is a view,
    # never a source of executable lines or a way to reconstruct an argv.
    tokens = data.decode("ascii").split(" ")
    if not 0 < len(tokens) <= 16384 or any(token not in VOCABULARY for token in tokens):
        raise ValueError("invalid history atom")


def shape(pipe):
    for stage in pipe.stages:
        if stage.edge:
            yield EDGES[stage.edge]
        yield stage.name
        if stage.wallet and stage.wallet.rights:
            yield GRANT
        if stage.arms:
            yield "{"
            for i, arm in enumerate(stage.arms):
                if i:
                    yield ","
                yield from shape(arm)
            yield "}"
            yield "join"
            yield stage.args["mode"]
        elif stage.name in TOOLS:
            for param in TOOLS[stage.name].params:
                if param.name not in stage.args:
                    continue
                if not param.position:
                    yield "--"+param.flag
                if param.type != "bool":
                    yield REDACTED
        elif stage.name == "sysinfo":
            if stage.args["json"]:
                yield "--json"
        elif stage.name in DISPOSITION or stage.name in LAYER_COMMANDS or stage.name == "crucible":
            yield REDACTED
    if pipe.read:
        yield "<"
        yield REDACTED
    if pipe.write:
        yield ">>" if pipe.append else ">"
        yield REDACTED


def skeleton(body):
    for i, step in enumerate(body):
        if i:
            yield ";"
        if isinstance(step, Spawn):
            yield from ("spawn", REDACTED, "=")
            yield from shape(step.pipeline)
            yield from ("within", REDACTED)
        elif isinstance(step, Transaction):
            yield "try"
            if step.parent:
                yield from ("--stack", REDACTED)
            if step.preview:
                yield "--preview"
            if step.name:
                yield REDACTED
            yield "{"
            yield from skeleton(step.body)
            yield "}"
            if step.fallback is not None:
                yield from ("on_fail", "{")
                yield from skeleton(step.fallback)
                yield "}"
        else:
            yield from shape(step)


@contextmanager
def locked(path):
    if path is None:
        yield
        return
    descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def read_existing(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise PermissionError("history needs a private regular file")
        return Workspace.decode(stream.read(CAPACITY+1), domain=DOMAIN, validate=validate)


def publish(path, document):
    name = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".vesh-", delete=False) as pending:
            name = pending.name
            pending.write(document.encode())
            pending.flush()
            os.fsync(pending.fileno())
        os.replace(name, path)
        name = None
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        if name:
            os.unlink(name)


class History:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        with locked(self.path):
            self.document = read_existing(self.path) if self.path else None
            if self.document is None:
                self.document = Workspace(domain=DOMAIN, validate=validate)
                if self.path:
                    publish(self.path, self.document)

    def _change(self, operation):
        with locked(self.path):
            pending = self.document.fork(self.document.actor)
            if self.path:
                disk = read_existing(self.path)
                if disk is None:
                    raise FileNotFoundError("history was removed")
                pending.merge(disk)
            operation(pending)
            if self.path:
                publish(self.path, pending)
            self.document = pending

    def append(self, program):
        if not program.body:
            return
        data = " ".join(skeleton(program.body)).encode("ascii")
        self._change(lambda doc: doc.edit(len(doc), 0, (data,)))

    def merge(self, packet):
        peer = Workspace.decode(packet, domain=DOMAIN, validate=validate)
        self._change(lambda doc: doc.merge(peer))

    def render(self):
        return b"".join(str(i).encode()+b"  "+item+b"\n" for i, item in
                        enumerate(self.document.values(), 1))

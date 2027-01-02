"""Tab completion over cached schemas. Preview only a page already shown to the user."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import islice
import re
import struct

import local_library
from prism_columns import Layout, OPS
from prism_schema import CliDiag, TOOLS
from vesh_plan import BYTES, Compiler, DIAGNOSTICS, LINUX_LINES, Pipeline, shape
from vesh_syntax import Kind, TOKEN, compiler
from wallet import Right

LANES = struct.Struct("<64Q")
EXPORTS = {
    "candidates64": ("words", "u64", "u64"), "matches64": ("words", "u64", "u64"),
}
INPUT = {"Start": 1, "Bytes": 3, "Table": 4, "Any": 7}
EDGES = (Kind.ROW, Kind.TILE, Kind.LEGACY, Kind.DIAG)
STANDALONE = ("sysinfo", "help", "history", "exit")


@lru_cache(maxsize=1)
def evaluator():
    return local_library.load("services/preview/lane", "preview", EXPORTS)


def page(values):
    return LANES.pack(*values, *([0]*(64-len(values))))


def entry(tool):
    rights = tool.rights
    if tool.name == "cp-ref":
        rights &= ~Right.TRUNCATE
    if tool.name == "unlink":
        rights &= ~Right.READ
    mask = INPUT[tool.in_row]
    if tool.name == "vrel":
        mask |= 8
    return (int(rights) << 4) | mask


OPTIONS = page([entry(tool) for tool in TOOLS.values()])


def stages(source, wallet):
    bits = evaluator().call("candidates64", OPTIONS, 1 << shape(source), int(wallet.rights))
    return [name for i, name in enumerate(TOOLS) if bits & (1 << i)]


@dataclass(frozen=True)
class Sample:
    layout: Layout
    count: int
    columns: dict

    @classmethod
    def capture(cls, batch):
        indices = list(islice(batch.indices(), 64))
        columns = {name: page([batch.value(i, name) for i in indices])
                   for name in batch.layout.names if name not in batch.layout.text}
        return cls(batch.layout, len(indices), columns)

    def predict(self, text, wallet, bindings=None):
        # The source is never dispatched. A predicate can preview matching
        # values only from the last displayed page of exactly this schema.
        if not safe(text):
            return None
        try:
            steps = Compiler(wallet, bindings).compile(text).body
        except CliDiag:
            return None
        if not steps or not isinstance(steps[-1], Pipeline):
            return None
        pipe = steps[-1]
        stage = pipe.stages[-1]
        if pipe.effects or stage.name != "vrel" or stage.source != self.layout:
            return None
        args = stage.args
        key = args.get("field")
        if key not in self.columns:
            return None
        mask = (1 << self.count)-1
        for name, op in OPS.items():
            if name in args:
                mask &= evaluator().call("matches64", self.columns[key], op, args[name])
        return mask.bit_count(), self.count


def safe(text):
    # Avoid binding a directory while predicting fields. A previously
    # bound name is safe because projection only examines the wallet.
    return len(text) <= 2048 and len(text.encode()) <= 2048 and not re.search(
        r"\blet[ \t]+cap\b", text)


def lex(raw):
    out = bytearray(2048*TOKEN.size)
    n = compiler().call("scan", raw, out)
    if n > 2048:
        raise ValueError("incomplete token")
    return [(Kind(kind), start, end, raw[start:end].decode())
            for kind, start, end in TOKEN.iter_unpack(memoryview(out)[:n*TOKEN.size])]


def candidates(text, wallet, bindings=None):
    try:
        if not safe(text):
            return []
        raw = text.encode()
        tokens = lex(raw)
        if tokens and (tokens[-1][0] == Kind.SECRET or
                       raw[tokens[-1][2]:].strip(b" \t\n")):
            return []
        start = 0
        source = None
        legacy = False
        for i in range(len(tokens)-1, -1, -1):
            kind, begin, end, _ = tokens[i]
            if kind == Kind.STOP:
                start = i+1
                break
            if kind not in EDGES:
                continue
            start = i+1
            previous = Compiler(wallet, bindings).compile(raw[:begin]).body
            if not previous or not isinstance(previous[-1], Pipeline):
                return []
            source = previous[-1].output
            if kind == Kind.TILE and source == BYTES:
                if previous[-1].stages[-1].name != "crucible":
                    return []
                source = LINUX_LINES
            if kind == Kind.DIAG:
                source = DIAGNOSTICS
            elif kind == Kind.LEGACY:
                source = BYTES
                legacy = True
            break
        tail = tokens[start:]
        if tail and tail[0][3] == "prism" and tail[0][2] < len(raw):
            tail = tail[1:]
        words = stages(source, wallet)
        guest = (source is None or legacy) and wallet.rights & Right.DEVBOX
        if not tail or len(tail) == 1 and tail[0][2] == len(raw):
            prefix = tail[0][3] if tail else ""
            if source is None:
                words.extend(STANDALONE)
            if guest:
                words.append("crucible")
            return sorted(x for x in words if x.startswith(prefix))
        cmd = tail[0][3]
        if cmd == "crucible" and guest:
            # Do not search host PATH or boot a guest for completion.
            if len(tail) == 1 or (len(tail) == 2 and tail[1][2] == len(raw)
                                  and "exec".startswith(tail[1][3])):
                return ["exec"]
            if len(tail) == 2 and tail[1][3] == "exec":
                return ["--"]
            return []
        if cmd not in words:
            return []
        tool = TOOLS[cmd]
        last = re.search(r"[^ \t\n]+$", text)
        fragment = last[0] if last else ""
        if "=" in fragment:
            key, _, part = fragment.partition("=")
            param = tool.flags.get(key)
            if param is None:
                return []
            if cmd == "vwire" and key == "--format":
                names = (["json", "frame"] if isinstance(source, Layout) else
                         ["utf8", "hex", "unhex", "word", "raw", "json", "inspect", "frame"])
                if isinstance(source, Layout) and source.text:
                    names.remove("frame")
                return [key+"="+v for v in names if v.startswith(part)]
            if (param.type != "Field" and key != "--project") or not isinstance(source, Layout):
                return []
            if key == "--join":
                return []
            return [key+"=@"+name for name in source.names
                    if name.startswith(part.removeprefix("@"))
                    and (key in ("--group", "--project") or name not in source.text)]
        used = {word for k, _, end, word in tail if k == Kind.FLAG and end != len(raw)}
        return [key+("" if p.type == "bool" else "=") for key, p in tool.flags.items()
                if key not in used and key.startswith(fragment)]
    except (CliDiag, ValueError):
        return []


def interactive(runtime, terminal):
    """Install a readline completer without recording raw lines in readline."""
    import readline
    from prism_schema import parser
    from vesh_plan import gate
    # Cold native builds happen before the first prompt.
    evaluator()
    compiler()
    parser()
    gate()
    terminal.capture = Sample.capture
    cache = []

    def complete(_, index):
        if index == 0:
            text = readline.get_line_buffer()[:readline.get_endidx()]
            cache.clear()
            cache.extend(candidates(text, runtime.wallet, runtime.bindings))
            if not cache and terminal.sample:
                preview = terminal.sample.predict(text, runtime.wallet, runtime.bindings)
                if preview:
                    count, size = preview
                    terminal.text(f"\n{count} of {size} sampled rows match\n".encode())
                    readline.redisplay()
        return cache[index] if index < len(cache) else None

    readline.set_auto_history(False)
    readline.set_completer_delims(" \t\n|>;")
    readline.set_completer(complete)
    if "libedit" in readline.__doc__:
        readline.parse_and_bind("bind ^I rl_complete")
    else:
        readline.parse_and_bind("tab: complete")

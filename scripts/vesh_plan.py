"""Lower the Vesper AST to a typed, capability-bound execution plan once."""
from dataclasses import dataclass, field, replace
from functools import lru_cache
import re
import struct

import local_library
from key_service import ACTIONS, NEED_INPUT, valid_name
from prism_columns import Layout
from prism_relation import Pair, plan as relation
from prism_scan import MATCH, METRICS
from prism_schema import CliDiag, TOOLS, Value
from prism_wire import FRAME, WORD
from vesh_syntax import ERRORS, Kind, SyntaxFault, parse
from wallet import DIRECTORY, RO, Right, Wallet, relative

BYTES = "Bytes"
LINUX_LINES = Layout(("line", "offset", "text"), frozenset({"text"}))
START, RAW, TABLE, TWIN, ANY = range(5)
LINK, ENTER, LEAVE, SPAWN, AWAIT, CANCEL, ADOPT = range(1, 8)
WRITE, EMIT, DEVICE, AUTHORITY = 1, 2, 4, 8
OP = struct.Struct("<IIQQQQ")
ERROR = {
    1: ("E_PLAN", "invalid effect trace"),
    2: ("E_SCHEMA", "incompatible typed pipeline"),
    3: ("E0302", "job requires await_job, cancel_job or adopt_daemon"),
    4: ("E0303", "job is unavailable or already consumed"),
    5: ("E0402", "job ownership cannot cross a transaction boundary"),
    6: ("E_EFFECT", "nondeferrable effects require a settled transaction"),
}
DISPOSITION = {"await_job": AWAIT, "cancel_job": CANCEL, "adopt_daemon": ADOPT}
FILES = {"walk", "lsd", "cp-ref", "xmv", "unlink", "scrub"}
MODIFY = FILES-{"walk", "lsd"}
LAYER_COMMANDS = {"undo", "commit", "discard", "diff"}
DIR_ROWS = Layout(("inode", "size", "mode", "depth", "path"), frozenset({"path"}))
COPY = Layout(("source", "target", "size", "shared", "path"), frozenset({"path"}))
REMOVED = Layout(("inode", "size", "path", "undo"), frozenset({"path"}))
DIAGNOSTICS = Layout(("code", "offset", "message", "capability", "recovery"),
                     frozenset({"code", "message", "capability", "recovery"}))
TASKS = Layout(("job", "state", "fuel", "stack", "escrow", "cache"), frozenset({"state"}))
PULSE = Layout(TASKS.names+("sample", "trend"), TASKS.text)
SPANS = Layout(("sequence", "job", "stage", "start_ns", "duration_ns", "outcome"),
               frozenset({"stage", "outcome"}))
SERVICES = {
    Right.NETWORK: ("@net", "api_grant"),
    Right.SYSSTAT: ("@sys", "supervisor"),
    Right.TRACE: ("@trace", "ring"),
    Right.STORE: ("@store", "astral"),
    Right.ADMIN: ("@admin", "wallet"),
    Right.POD: ("@pod", "cluster"),
    Right.KEY: ("@key", "vault"),
    Right.GRAFT: ("@graft", "policy"),
}
MODES = {"+"+r.name.lower(): r for r in Right if r & DIRECTORY}
MODES["+write"] = Right.CREATE | Right.TRUNCATE


@lru_cache(maxsize=1)
def gate():
    return local_library.load("services/pipeline", "plan",
                              {"validate": ("bytes",), "speculate": ("u64",)*5})


def shape(layout):
    if layout is None:
        return START
    if layout == BYTES:
        return RAW
    return TWIN if isinstance(layout, Pair) else TABLE


@dataclass(frozen=True, repr=False)
class Stage:
    name: str
    args: dict
    offset: int
    source: object
    output: object
    edge: int = 0
    effects: int = 0
    wallet: Wallet | None = None
    destination: Wallet | None = None
    arms: tuple = ()


@dataclass(frozen=True, repr=False)
class Pipeline:
    stages: tuple
    output: object
    effects: int
    offset: int
    read: bytes | None = None
    write: bytes | None = None
    append: bool = False
    io: Wallet | None = None


@dataclass(frozen=True, repr=False)
class Spawn:
    job: str
    pipeline: Pipeline
    milliseconds: int
    offset: int


@dataclass(frozen=True, repr=False)
class Transaction:
    body: tuple
    fallback: tuple | None
    preview: bool
    parent: str | None
    name: str | None
    offset: int


@dataclass(frozen=True, repr=False)
class Program:
    body: tuple
    evidence: bytes
    authority: Wallet

    def verify(self):
        error = gate().call("validate", self.evidence)
        if error:
            code, reason = ERROR[error >> 32]
            raise CliDiag(code, error & 0xffffffff, reason)
        return self


@dataclass
class Bindings:
    values: dict = field(default_factory=dict, repr=False)
    caps: dict = field(default_factory=dict, repr=False)

    def copy(self):
        return Bindings(self.values.copy(), self.caps.copy())


def narrow(wallet, bindings, rights, at):
    """Narrow the prompt and every previously derived lexical directory."""
    mask = Right(rights)
    try:
        limited = wallet.project(mask, wallet.rights)
        if bindings:
            fresh = {"cwd": limited}
            for name, directory in bindings.caps.items():
                if name != "cwd" and mask & DIRECTORY:
                    fresh[name] = directory.project(directory.rights & mask, mask)
            bindings.caps = fresh
        return limited
    except PermissionError:
        raise CliDiag("E_CAP_DENIED", at, "cannot add rights or omit lookup") from None


def literal(token, env):
    text = token.raw
    if token.kind == Kind.VAR:
        if text[1:] not in env.values:
            raise CliDiag("E_BIND", token.start, "expected a bound data value")
        return env.values[text[1:]]
    if token.kind == Kind.PATH:
        text = text[4:]
    if token.kind == Kind.SECRET:
        text = text[6:]
    if token.kind in (Kind.STRING, Kind.PATH, Kind.SECRET):
        if text.startswith("'"):
            text = text[1:-1]
        else:
            escapes = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}
            text = re.sub(r"\\(.)", lambda m: escapes[m[1]], text[1:-1])
    if token.kind == Kind.PATH:
        checked_path(Value(text), token.start)
    return Value(text, secret=token.kind == Kind.SECRET)


def checked_path(value, at):
    try:
        if value.secret or value.glob:
            raise ValueError()
        return relative(value.data)
    except ValueError:
        raise CliDiag("E_PATH", at, "expected a nonempty relative path") from None


def grant_name(token):
    if token.kind not in (Kind.VAR, Kind.WORD):
        raise CliDiag("E_CAP_DENIED", token.start, "a named capability is required")
    return token.raw.removeprefix("$")


def argument(node, env, granted=None):
    t = node.tokens
    if len(t) == 1:
        return literal(t[0], env)
    if granted is None or grant_name(t[3]) != granted:
        raise CliDiag("E_CAP_DENIED", node.offset, "glob requires the bound directory grant")
    value = literal(t[5], env)
    if value.secret or value.glob:
        raise CliDiag("E0200", node.offset, "expected a segment pattern")
    return Value(value.data, glob=True)


def tool_shape(name, args, source, at):
    if name in FILES:
        return START, (DIR_ROWS if name in ("walk", "lsd") else
                       COPY if name in ("cp-ref", "xmv") else REMOVED)
    if name == "astral":
        action = args["arg_action"]
        no_target = {"status", "list", "import", "rollback"}
        if (action not in no_target | {"inspect", "switch", "verify", "closure"}
                or action in no_target and "arg_target" in args
                or action == "switch" and "arg_target" not in args):
            raise CliDiag("E_FLAG", at, "invalid store command or target")
        return (RAW if action == "import" else START), BYTES
    if name == "try":
        action = args["arg_action"]
        if (action not in {"preview", "list", "diff", "commit", "discard"}
                or (action != "list") != ("arg_layer" in args)):
            raise CliDiag("E_FLAG", at, "expected a named layer or generation")
        return START, BYTES
    if name == "archive":
        if "name" in args and (args.get("unpack") or "tree" in args):
            raise CliDiag("E_FLAG", at, "a name is only needed when packing one file")
        if "tree" in args and not args.get("unpack"):
            return START, BYTES
        return RAW, BYTES
    if name == "vault":
        if args["action"] not in ACTIONS or not valid_name(args["key"]):
            raise CliDiag("E_FLAG", at, "invalid key alias or operation")
        return (RAW if args["action"] in NEED_INPUT else START), BYTES
    if name == "vscan":
        if args.get("metrics") and "arg_needle" in args:
            raise CliDiag("E_FLAG", at, "metrics does not take a literal")
        if "arg_needle" in args and not 1 <= len(args["arg_needle"].encode()) <= 4096:
            raise CliDiag("E_FLAG", at, "literal must contain 1..4096 bytes")
        return RAW, METRICS if args.get("metrics") else MATCH
    if name == "vrel":
        return shape(source), relation(source, args, at)
    if name in ("vsort", "vtop"):
        if not isinstance(source, Layout):
            raise CliDiag("E_SCHEMA", at, "a table is required")
        by = args.get("by")
        if by and (by not in source.names or by in source.text):
            raise CliDiag("E_SCHEMA", at, "sort requires an unsigned field")
        return TABLE, source
    if name in ("vwire", "vpatch"):
        if args.get("width", 1) not in (1, 2, 4, 8):
            raise CliDiag("E1599", at, "word width must be 1, 2, 4 or 8")
        if name == "vpatch":
            if args["value"] >= 1 << (8*args["width"]):
                raise CliDiag("E1599", at, "value exceeds the word width")
            return RAW, BYTES
        form = args.get("format", "word" if any(x in args for x in ("offset", "width", "little"))
                        else "json" if isinstance(source, Layout) else "utf8")
        args["format"] = form
        if form != "word" and any(k in args for k in ("offset", "width", "little")):
            raise CliDiag("E_FLAG", at, "word options need the word format")
        if form in ("utf8", "hex", "unhex", "raw"):
            return RAW, BYTES
        if form in ("json", "frame"):
            if form == "frame" and isinstance(source, Layout) and source.text:
                raise CliDiag("E_SCHEMA", at, "a numeric frame needs a numeric projection")
            return ANY, BYTES
        if form == "word":
            return RAW, WORD
        if form == "inspect":
            return RAW, FRAME
        raise CliDiag("E_FLAG", at, "unrecognized wire format")
    if name in ("ps-cap", "pulse-top", "trace-span"):
        return START, {"trace-span": SPANS, "pulse-top": PULSE, "ps-cap": TASKS}[name]
    expected = {"Start": START, "Any": ANY, "Bytes": RAW}
    return expected[TOOLS[name].in_row], BYTES


class Compiler:
    def __init__(self, wallet, bindings=None):
        self.authority = self.wallet = wallet
        self.bindings = bindings.copy() if bindings else Bindings(caps={"cwd": wallet})
        self.trace = bytearray()
        self.jobs = {}
        self.serials = set()

    def emit(self, opcode, offset, *fields):
        self.trace += OP.pack(opcode, offset, *fields, *([0]*(4-len(fields))))

    def compile(self, text):
        try:
            tree = parse(text)
        except SyntaxFault as exc:
            raise CliDiag("E_SYNTAX", exc.offset, ERRORS[exc.code]) from None
        return Program(self.script(tree, self.bindings), bytes(self.trace), self.authority).verify()

    def script(self, tree, env):
        body = []
        for node in tree.children:
            t = node.tokens
            if node.kind == Kind.LET:
                is_cap = t[1].raw == "cap"
                name = t[2 if is_cap else 1].raw
                if name in env.values or name in env.caps or name in self.jobs:
                    raise CliDiag("E_BIND", node.offset, "name already bound")
                value = argument(node.children[0], env)
                if is_cap:
                    suffix = checked_path(value, t[-1].start)
                    try:
                        env.caps[name] = self.wallet.subdir(suffix, self.wallet.rights & DIRECTORY)
                    except (OSError, ValueError):
                        raise CliDiag("E_CAP_DENIED", t[-1].start, "cannot bind this directory") from None
                else:
                    env.values[name] = value
            elif node.kind == Kind.SPAWN:
                name = t[1].raw
                if name in self.jobs or name in env.values or name in env.caps:
                    raise CliDiag("E_BIND", t[1].start, "job name already bound")
                pipe, timeout = node.children
                plan = self.pipeline(pipe, env, nested=True)
                if plan.effects & (AUTHORITY | EMIT | DEVICE):
                    raise CliDiag("E_EFFECT", node.offset, "background jobs require deferrable effects")
                unit = timeout.tokens[0].raw.replace(".", "")
                value = int(unit[:-2]) if unit.endswith("ms") else 1000*int(unit[:-1])
                slot = next((i for i in range(64) if i not in self.serials), None)
                if slot is None:
                    raise CliDiag("E_LIMIT", node.offset, "more than 64 outstanding jobs")
                self.serials.add(slot)
                self.jobs[name] = (slot, plan)
                self.emit(SPAWN, node.offset, slot)
                body.append(Spawn(name, plan, value, node.offset))
            elif node.kind == Kind.TRY:
                header = [x.raw for x in t[:next(i for i, x in enumerate(t) if x.kind == Kind.BLOCK)]]
                preview, parent = "--preview" in header, header[2] if "--stack" in header else None
                names = header[3 if parent else 2 if preview else 1:]
                name = names[0] if names else None
                self.emit(ENTER, node.offset)
                trial = self.script(node.children[0], env.copy())
                self.emit(LEAVE, node.offset)
                fallback = None
                if len(node.children) == 2:
                    self.emit(ENTER, node.offset)
                    fallback = self.script(node.children[1], env.copy())
                    self.emit(LEAVE, node.offset)
                body.append(Transaction(trial, fallback, preview, parent, name, node.offset))
            else:
                body.append(self.pipeline(node, env))
        return tuple(body)

    def _project(self, tool, bindings, args, env, direct):
        rights = tool.rights
        if tool.name == "archive" and "tree" in args:
            # Only the I/O adapter sees this grant. The codec receives
            # plain rows and byte slices under its original pure ceiling.
            rights = Right.LOOKUP | Right.CREATE if args.get("unpack") else RO
        need = rights
        if tool.name == "unlink" and not isinstance(args.get("arg_name"), Value):
            need &= ~Right.READ
        if tool.name == "cp-ref" and not args.get("replace"):
            need &= ~Right.TRUNCATE
        if not rights:
            if bindings:
                raise PermissionError()
            return None, None
        if not (rights & DIRECTORY):
            key, service = SERVICES[rights]
            if not direct and bindings != {key: (service, None)}:
                raise PermissionError()
            return self.wallet.project(rights, rights, rights), None
        if not bindings and direct:
            bindings = {"@cwd": ("cwd", None)}
        if not bindings or set(bindings)-{"@cwd", "@dir"}:
            raise PermissionError()

        def one(which, ceiling, required):
            label, mask = bindings[which]
            base = env.caps.get(label)
            if base is None:
                raise PermissionError()
            if mask is None:
                mask = required
            return base.project(mask, ceiling, required)

        if len(bindings) == 2:
            if tool.name not in ("cp-ref", "xmv"):
                raise PermissionError()
            src = RO if tool.name == "cp-ref" else Right.LOOKUP | Right.UNLINK
            dst = Right.LOOKUP | Right.CREATE
            if args.get("replace"):
                dst |= Right.TRUNCATE
            return (one("@cwd", src, src),
                    one("@dir", dst | (rights & Right.TRUNCATE), dst))
        wallet = one(next(iter(bindings)), rights, need)
        return wallet, wallet if tool.name in ("cp-ref", "xmv") else None

    def _command(self, name, params, grants, env, at, source, edge, *, direct=False, nested=False):
        if name == "vesh" and params and params[0][0] is None:
            value = params[0][1]
            if not value.secret and not value.glob and value.data in LAYER_COMMANDS:
                name, params = value.data, params[1:]
        effects = 0
        wallet = destination = None
        expected, output, args = START, BYTES, {}
        if len(params) == 1 and params[0][:2] == ("--help", None) and name in TOOLS:
            name, params = "help", [(None, Value(name), at)]
        if name not in TOOLS and name != "crucible" and grants:
            raise CliDiag("E_CAP_DENIED", at, "unexpected grant")
        if name in TOOLS:
            tool = TOOLS[name]
            args = tool.parse(params, at)
            try:
                wallet, destination = self._project(tool, grants, args, env, direct)
            except PermissionError:
                raise CliDiag("E_CAP_DENIED", at, "missing or excessive stage grant") from None
            if source is None and name == "astral" and args["arg_action"] == "import":
                source = BYTES
            if (source is None and (tool.in_row == "Bytes" or name == "vwire")
                    and (name != "archive" or "tree" not in args or args.get("unpack"))
                    and (name != "vault" or args["action"] in NEED_INPUT)):
                source = BYTES
            expected, output = tool_shape(name, args, source, at)
            if "FsWrite" in tool.effects or (name == "archive" and args.get("unpack") and "tree" in args):
                effects = WRITE
            if name in ("pod", "fetch"):
                effects = EMIT
            if name in ("cap", "try", "astral", "graft", "vault"):
                effects = AUTHORITY
            if name == "cap":
                if nested or self.jobs:
                    raise CliDiag("E_EFFECT", at, "settle jobs before reducing session rights")
                self.wallet = narrow(self.wallet, env, args["rights"], at)
        elif name == "crucible":
            if (len(params) < 3 or params[0][:2] != (None, Value("exec"))
                    or params[1][:2] != ("--", None)
                    or any(k or v.secret or v.glob for k, v, _ in params[2:])):
                raise CliDiag("E_FLAG", at, "expected crucible exec -- COMMAND [ARG ...]")
            if edge and edge != Kind.LEGACY:
                raise CliDiag("E_SCHEMA", at, "use |~> for Linux byte input")
            try:
                wallet = self.wallet.project(Right.DEVBOX, Right.DEVBOX, Right.DEVBOX)
                if grants:
                    if set(grants) != {"@cwd"}:
                        raise PermissionError()
                    base = env.caps.get(grants["@cwd"][0])
                    if not base:
                        raise PermissionError()
                    destination = base.project(RO, RO, RO)
            except PermissionError:
                raise CliDiag("E_CAP_DENIED", at, "missing devbox or invalid directory grant") from None
            args = {"argv": tuple(value.data for _, value, _ in params[2:])}
            source, expected, effects = BYTES, RAW, EMIT
        elif name == "sysinfo":
            if params and not (len(params) == 1 and params[0][:2] == ("--json", None)):
                raise CliDiag("E_FLAG", at, "sysinfo accepts only --json")
            args["json"] = bool(params)
        elif name in DISPOSITION or name in LAYER_COMMANDS or name in ("help", "history", "exit"):
            if any(key or val.secret or val.glob for key, val, _ in params):
                raise CliDiag("E_FLAG", at, "expected plain positional arguments")
            words = [v.data for _, v, _ in params]
            if name in DISPOSITION:
                if nested or len(words) != 1:
                    raise CliDiag("E0402", at, "expected one foreground job disposition")
                job = words[0]
                if job not in self.jobs:
                    raise CliDiag("E0303", at, ERROR[4][1])
                slot, pipe = self.jobs.pop(job)
                self.serials.remove(slot)
                self.emit(DISPOSITION[name], at, slot)
                args["job"] = job
                if name == "await_job":
                    output, effects = pipe.output, pipe.effects
                elif name == "adopt_daemon" and pipe.effects:
                    raise CliDiag("E_EFFECT", at, "only read-only work may be adopted")
            elif name in LAYER_COMMANDS:
                if nested or (len(words) != 1 and not (name == "commit" and words)):
                    raise CliDiag("E_FLAG", at, "expected a retained layer or undo number")
                if name == "undo" and self.wallet.rights & DIRECTORY != DIRECTORY:
                    raise CliDiag("E_CAP_DENIED", at, "undo requires full directory authority")
                args["layer"] = words[0]
                if name == "commit" and words[1:]:
                    if any(not re.fullmatch("[0-9]{1,2}", w) or int(w) >= 31 for w in words[1:]):
                        raise CliDiag("E_FLAG", at, "expected slot numbers 0..30")
                    args["slots"] = tuple(map(int, words[1:]))
                effects = AUTHORITY
            elif name == "help":
                if len(words) > 1 or (words and words[0] not in TOOLS):
                    raise CliDiag("E_COMMAND", at, "expected a Prism tool name")
                args["tool"] = words[0] if words else None
            elif name == "exit" and self.jobs:
                raise CliDiag("E0302", at, ERROR[3][1])
            elif words or nested:
                raise CliDiag("E_FLAG", at, "expected a foreground session command")
            else:
                effects = AUTHORITY
        else:
            raise CliDiag("E_COMMAND", at, "unknown Vesh command")
        return Stage(name, args, at, source, output, edge, effects, wallet, destination), expected

    def _bind(self, node, env, source, edge, nested):
        t = node.tokens
        name = t[1 if t[0].raw == "prism" else 0].raw
        grants, params = {}, []
        for part in node.children:
            p = part.tokens
            if part.kind == Kind.GRANT:
                key = p[0].raw
                if key in grants:
                    raise CliDiag("E_CAP_DENIED", part.offset, "duplicate grant")
                mask = None
                if key == "@dir":
                    mask = Right(0)
                    for flag in p[2:-3:2]:
                        if flag.raw not in MODES or mask & MODES[flag.raw]:
                            raise CliDiag("E_CAP_DENIED", flag.start, "invalid or duplicate mode")
                        mask |= MODES[flag.raw]
                grants[key] = (grant_name(p[-1]), mask)
            elif part.kind == Kind.OPTION:
                params.append((p[0].raw, literal(p[2], env) if len(p) > 1 else None, part.offset))
            else:
                bound = next(iter(grants.values()))[0] if len(grants) == 1 else None
                params.append((None, argument(part, env, bound), part.offset))
        return self._command(name, params, grants, env, node.offset, source, edge, nested=nested)

    def _fork(self, node, env, source, edge):
        mode = node.tokens[-1].raw
        labels = [a.tokens[0].raw for a in node.children if len(a.tokens) > 1 and a.tokens[1].kind == Kind.ARM]
        if len(set(labels)) != len(labels):
            raise CliDiag("E_BIND", node.offset, "duplicate fork arm")
        if len(node.children) > 16:
            raise CliDiag("E_LIMIT", node.offset, "at most 16 fork arms")
        arms = tuple(self.pipeline(a.children[0], env, nested=True, incoming=source)
                     for a in node.children)
        if any(a.effects for a in arms):
            raise CliDiag("E_EFFECT", node.offset, "fork needs independent read-only stages")
        layouts = [a.output for a in arms]
        if mode == "concat" and all(layout == layouts[0] for layout in layouts):
            output = layouts[0]
        elif mode == "pair" and len(arms) == 2 and all(isinstance(t, Layout) for t in layouts):
            output = Pair(*layouts)
        else:
            raise CliDiag("E_SCHEMA", node.offset, "join concat needs equal layouts, pair needs two tables")
        return Stage("fork", {"mode": mode}, node.offset, source, output, edge, arms=arms), shape(source)

    def pipeline(self, node, env, *, nested=False, incoming=None):
        read = write = io = None
        append = False
        rights = Right(0)
        for part in node.children:
            if part.kind == Kind.REDIR:
                op, arg = part.tokens
                path = checked_path(literal(arg, env), arg.start)
                if op.kind == Kind.READ:
                    if incoming is not None:
                        raise CliDiag("E_SCHEMA", part.offset, "input already bound")
                    read = path
                    rights |= RO
                else:
                    write, append = path, op.kind == Kind.APPEND
                    rights |= Right.LOOKUP | Right.CREATE | Right.TRUNCATE
                    if append:
                        rights |= Right.READ
                try:
                    io = self.wallet.project(rights, rights, rights)
                except PermissionError:
                    raise CliDiag("E_CAP_DENIED", part.offset, "redirection exceeds directory grant") from None
        stages, edge = [], 0
        previous = BYTES if read else incoming
        effects = WRITE if write else 0
        for index, part in enumerate(node.children):
            if part.kind == Kind.REDIR:
                break
            if part.kind == Kind.EDGE:
                edge = part.tokens[0].kind
                continue
            source = DIAGNOSTICS if edge == Kind.DIAG else BYTES if edge == Kind.LEGACY else previous
            if part.kind == Kind.FORK:
                stage, expected = self._fork(part, env, source, edge)
            else:
                stage, expected = self._bind(part, env, source, edge, nested)
            if stage.name == "crucible" and index+1 < len(node.children):
                following = node.children[index+1]
                if following.kind == Kind.EDGE and following.tokens[0].kind == Kind.TILE:
                    stage = replace(stage, output=LINUX_LINES)
            if not stages and previous is None:
                previous = stage.source
            self.emit(LINK, part.offset, shape(previous), expected, edge, stage.effects)
            stages.append(stage)
            previous = stage.output
            effects |= stage.effects
        if isinstance(previous, Pair):
            raise CliDiag("E_SCHEMA", node.offset, "paired tables require a join")
        if write:
            self.emit(LINK, node.offset, shape(previous), ANY, 0, WRITE)
        if any(s.name == "cap" for s in stages) and (read or write or len(stages) > 1):
            raise CliDiag("E_EFFECT", node.offset, "cap must stand alone")
        if any(s.name == "exit" for s in stages) and (write or len(stages) > 1):
            raise CliDiag("E_EFFECT", node.offset, "exit must stand alone")
        return Pipeline(tuple(stages), BYTES if write else previous, effects, node.offset,
                        read, write, append, io)

    def direct(self, name, argv):
        """argv boundaries come from the caller. Never tokenize them as Vesh."""
        params, positional = [], False
        flags = TOOLS[name].flags if name in TOOLS else {}
        args = iter(enumerate(argv, 1))
        for i, word in args:
            if not positional and word == "--":
                positional = True
            elif not positional and word.startswith("--"):
                key, eq, val = word.partition("=")
                if not eq:
                    val = None
                    if key in flags and flags[key].type != "bool":
                        _, val = next(args, (0, None))
                params.append((key, Value(val) if val is not None else None, i))
            else:
                params.append((None, Value(word), i))
        stage, expected = self._command(name, params, {}, self.bindings, 0, None, 0, direct=True)
        self.emit(LINK, 0, shape(stage.source), expected, 0, stage.effects)
        pipe = Pipeline((stage,), stage.output, stage.effects, 0)
        return Program((pipe,), bytes(self.trace), self.authority).verify()

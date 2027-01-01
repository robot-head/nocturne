"""Specialize a closed Vesh pipeline into a single borrowed-slice Vesper export."""
import json
import os
from pathlib import Path
import platform
from string import Template
import subprocess
import sys
from tempfile import TemporaryDirectory

from blake3 import blake3

from native import compile_object
from prism_columns import OPS
from prism_schema import CliDiag
from rv64 import zig
from vesh_plan import Compiler, Pipeline
from vesh_syntax import Kind
from wallet import Wallet

ROOT = Path(__file__).resolve().parents[1]
STREAM = ROOT/"services/vesh/stream"
TARGETS = {"x86_64": ("x86_64-unknown-linux-gnu", "x86_64-linux-none", 62),
           "aarch64": ("aarch64-unknown-linux-gnu", "aarch64-linux-none", 183),
           "riscv64": ("riscv64gc-unknown-linux-gnu", "riscv64-linux-none", 243)}
EXPORT = {"feed": ("bytes", "u64", "word_buffer", "buffer")}
MANIFEST = """[package]
name = "@nocturne/compiled-pipeline"
version = "0.1.0"
edition = "2026"
capability_ceiling = {effects}

[dependencies]
"@nocturne/vesh-stream" = {{ version = "^0.1", path = "../../../services/vesh/stream" }}
"""
COLUMNS = '"@nocturne/prism-columns" = { version = "^0.1", path = "../../../prism/columns" }\n'


def plan(text):
    return stream_pipeline(Compiler(Wallet()).compile(text))


def stream_pipeline(checked):
    """Restrict a checked program to a single closed numeric stream."""
    if len(checked.body) != 1 or not isinstance(checked.body[0], Pipeline):
        raise CliDiag("E_BUILD", 0, "expected a single streaming pipeline")
    pipe = checked.body[0]
    if (pipe.effects or pipe.read is not None or pipe.write is not None or not pipe.stages
            or any(s.wallet or s.destination or s.arms for s in pipe.stages)):
        raise CliDiag("E_BUILD", pipe.offset, "a service accepts only stdin and stdout")
    scan, *rest = pipe.stages
    if scan.name != "vscan" or scan.args.keys()-{"metrics", "arg_needle", "threads"}:
        raise CliDiag("E_BUILD", scan.offset, "a service starts with vscan")
    if scan.args.get("threads", 1) != 1:
        raise CliDiag("E_BUILD", scan.offset, "the service has one execution context")
    keys = set(OPS) | {"field", "project", "count", "sum"}
    for i, stage in enumerate(rest):
        if (stage.edge not in (Kind.ROW, Kind.TILE) or stage.name != "vrel"
                or stage.args.keys()-keys):
            raise CliDiag("E_BUILD", stage.offset, "expected a typed vrel filter, projection or reduction")
        if {"count", "sum"} & stage.args.keys() and i+1 != len(rest):
            raise CliDiag("E_BUILD", stage.offset, "a streaming reduction must be last")
    return pipe


def record(fields):
    """Only schema names chosen by Prism and decimal indices reach Vesper source."""
    lines = []

    def append(text):
        lines.append(f'pos = append(inout dst, pos, in {json.dumps(text)}.as_bytes());')

    for i, (name, value) in enumerate(fields):
        append((',' if i else '{') + json.dumps(name) + ':')
        lines.append(f'pos = decimal(inout dst, pos, {value});')
    append('}\n')
    return '\n'.join(lines)


def predicates(pipe):
    """Resolve projected field names back to the input tile once."""
    names = pipe.stages[0].output.names
    for stage in pipe.stages[1:]:
        for op in OPS:
            if op in stage.args:
                yield names.index(stage.args["field"]), op, int(stage.args[op])


def specialize(text, package):
    generate(plan(text), package, guest=False)


def generate(pipe, package, *, guest):
    scan = pipe.stages[0]
    names = scan.output.names
    setup = ""
    literal = scan.args.get("arg_needle")
    if literal is not None:
        imports = "prefix_table, literal_step"
        setup = """let pattern = include_str("data/literal.txt");
        let mut links = [0u16; 4096];
        if !prefix_table(in pattern.as_bytes(), inout links[0..4096]) {
            seal(inout state);
            return u64::MAX;
        }"""
        breaks = literal.count("\n")
        step = f"literal_step(inout state, symbol, in pattern.as_bytes(), in links[0..4096], {breaks})"
    else:
        imports = "metric_step" if scan.args.get("metrics") else "line_step"
        step = f"{imports}(inout state, symbol)"

    def cell(name):
        return f"tile.try_get({16 * names.index(name)}u64 +% lane).unwrap_or(0)"

    filters, clauses = [], []
    for index, op, value in predicates(pipe):
        if guest:
            # The isolated worker has integer context only. Keep the
            # same tile order without probing for SIMD facilities.
            operator = {"eq": "==", "gt": ">", "ge": ">=", "lt": "<"}[op]
            clauses.append(f" && ({cell(names[index])} {operator} {value}u64)")
        else:
            filters.append(f"mask = mask & select(in tile, {16 * index}, n, {OPS[op]}, {value}u64);")
    args = pipe.stages[-1].args
    summary = ""
    reduce = "count" in args or "sum" in args
    consume = not reduce or bool(filters or clauses) or "sum" in args
    if reduce:
        imports += ", accumulate"
        value = cell(args["sum"]) if "sum" in args else "0u64"
        action = f"accumulate(inout state, {value});"
        summary = record((key, f"state.try_get({index}).unwrap_or(0)")
                         for index, key in enumerate(("count", "sum"), 12) if key in args)
    else:
        action = record((name, cell(name)) for name in pipe.output.names)

    template = Template((STREAM/"service.ves.in").read_text())
    code = template.substitute(imports=imports, setup=setup, step=step, width=len(names),
                               condition="".join(clauses), mutable="mut " if filters else "",
                               input="in tile: Slice[u64]," if consume else "",
                               source="in tile[0..96]," if consume else "",
                               sink="state: Slice[u64]" if reduce else "dst: Slice[u8]",
                               destination="state" if reduce else "dst",
                               position="" if reduce else "let mut pos = start;",
                               end="start" if reduce else "pos",
                               columns="use @nocturne/prism-columns::select;" if filters else "",
                               filters="\n".join(filters), action=action, summary=summary)
    manifest = MANIFEST.format(effects='["Isa", "Pulse", "DetFloat"]' if filters else '[]')
    (package/"src").mkdir(parents=True)
    (package/"Loom.toml").write_text(manifest + (COLUMNS if filters else ""))
    (package/"src/lib.ves").write_text(code)
    if literal is not None:
        (package/"data").mkdir()
        (package/"data/literal.txt").write_bytes(literal.encode("utf-8"))


def validate(path, arch, kind):
    with path.open("rb") as f:
        header = f.read(20)
    if (len(header) != 20 or header[:7] != b"\x7fELF\x02\x01\x01"
            or int.from_bytes(header[16:18], "little") != kind
            or int.from_bytes(header[18:20], "little") != TARGETS[arch][2]):
        raise ValueError("compiler returned an unexpected object")


def build(text, output, arch, *, relocatable=False, verify_reduction=False):
    # Place the generated package at a fixed depth relative to the
    # repository so no user path ever enters a manifest or compiler flag.
    if os.path.lexists(output):
        raise FileExistsError()
    directory = ROOT/"build"
    directory.mkdir(exist_ok=True, mode=0o700)
    with TemporaryDirectory(dir=directory) as temp:
        work = Path(temp)
        package = work/"pipeline"
        pipe = plan(text)
        report = None
        if verify_reduction:
            from reduction_proof import verify
            report = verify(pipe)
        generate(pipe, package, guest=False)
        triple, target, _ = TARGETS[arch]
        obj = compile_object(package, work, "service", EXPORT, triple, quiet=True)
        validate(obj, arch, 1)
        if relocatable:
            result = work/"feed.o"
            subprocess.run([*zig(), "ld.lld", "-r", "--gc-sections", "--entry=vesper_service_feed",
                            obj, "-o", result], check=True)
            validate(result, arch, 1)
        else:
            result = work/"service"
            subprocess.run([*zig(), "cc", "-target", target, "-std=c11", "-Werror", "-Wall",
                            "-Wextra", "-Os", "-static", "-ffreestanding", "-fno-builtin",
                            "-fno-stack-protector", "-nostdlib", "-Wl,-z,noexecstack", "-Wl,--gc-sections", "-g0",
                            STREAM/"linux.c", obj, "-o", result], check=True)
            validate(result, arch, 2)
        # Publish by hard link in the destination's filesystem. Even an
        # existing dangling symlink prevents replacement of a user's file.
        with TemporaryDirectory(dir=output.parent) as folder:
            staged = Path(folder)/"image"
            data = result.read_bytes()
            if report is not None:
                report.update(artifact=blake3(data).hexdigest(), target=arch,
                              kind="object" if relocatable else "executable",
                              source=blake3(text.encode() if isinstance(text, str) else text).hexdigest(),
                              generated=blake3((package/"src/lib.ves").read_bytes()).hexdigest())
            staged.write_bytes(data)
            staged.chmod(0o600 if relocatable else 0o700)
            os.link(staged, output)
        return report


def command(argv):
    from terminal import Invocation
    parser = Invocation(prog="vesh --build", allow_abbrev=False)
    parser.add_argument("file", type=Path, help="UTF-8 Vesh source")
    parser.add_argument("-o", "--output", required=True, type=Path, help="new file")
    parser.add_argument("--target", choices=TARGETS, default=platform.machine())
    parser.add_argument("--object", action="store_true", help="emit only the freestanding service object")
    parser.add_argument("--verify-reduction", action="store_true",
                        help="check the numeric reduction model in Lean and Logos and print JSON evidence")
    args = parser.parse_args(argv)
    if args.target not in TARGETS:
        parser.error("select a supported target")
    try:
        with args.file.open("rb") as source:
            text = source.read(65537)
        report = build(text, args.output, args.target, relocatable=args.object,
                       verify_reduction=args.verify_reduction)
        if report is not None:
            print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    except CliDiag as err:
        print(err, file=sys.stderr)
        return 2
    except FileExistsError:
        print("vesh: output already exists", file=sys.stderr)
        return 1
    except (OSError, subprocess.SubprocessError, ValueError):
        print("vesh: could not build service", file=sys.stderr)
        return 1
    return 0

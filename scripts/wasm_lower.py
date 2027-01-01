"""Lower a closed integer core module to the Vesper verified codegen subset.

The Vesper compiler checks the emitted Place IR and range certificate.
This handwritten translator is a separate trusted component. The only
guest-controlled text emitted here is a canonical unsigned integer.
"""
from dataclasses import dataclass
import re

from rv64 import ROOT
from wasm_integer import EMPTY, MAX_STACK, decode
from wasm_plan import PAGE, require

RUNTIME = ROOT/"lumen/integer/src/lib.ves"
READS = {0x28: (4, 0), 0x29: (8, 0),
         0x2c: (1, 32), 0x2d: (1, 0), 0x2e: (2, 32), 0x2f: (2, 0),
         0x30: (1, 64), 0x31: (1, 0), 0x32: (2, 64), 0x33: (2, 0),
         0x34: (4, 64), 0x35: (4, 0)}
WRITES = {0x36: 4, 0x37: 8, 0x3a: 1, 0x3b: 2, 0x3c: 1, 0x3d: 2, 0x3e: 4}
STATE = ("inout ram", "inout pages", "inout budget")


@dataclass(frozen=True)
class Label:
    number: int
    height: int
    result: bool


def literal(n):
    require(type(n) is int and 0 <= n < 1 << 64)
    return f"{n}u64"


def dispatch(blocks, lo, hi):
    if hi-lo == 1:
        return blocks[lo]
    mid = (lo+hi)//2
    left, right = dispatch(blocks, lo, mid), dispatch(blocks, mid, hi)
    return f"if pc < {literal(mid)} {{\n{left}\n}} else {{\n{right}\n}}"


def invoke(index, args):
    return f"guest{index}("+", ".join((*STATE, *args))+")"


class Lower:
    def __init__(self, program, index, table, maximum):
        self.program, self.index = program, index
        self.fn, self.table = program.functions[index], table
        self.maximum = maximum
        self.blocks, self.targets = [], []
        self.callees = set()
        self.depth = 0

    def label(self, height, kind=EMPTY):
        label = Label(len(self.targets), height, kind != EMPTY)
        self.targets.append(None)
        return label

    def mark(self, target):
        require(self.targets[target.number] is None)
        self.targets[target.number] = len(self.blocks)

    def jump(self, target, size):
        require(size >= target.height+int(target.result))
        move = f"s{target.height} = s{size-1}; " if target.result and size > target.height+1 else ""
        return move+f"pc = @{target.number};"

    def emit(self, stmt="", *, advance=True):
        if advance:
            stmt += f" pc = {literal(len(self.blocks)+1)};"
        self.blocks.append(stmt)

    def control(self, op, size, env):
        if op.code == 4:
            size -= 1
        require(size >= 0)
        end = self.label(size, op.args[0])
        loop = self.label(size) if op.code == 3 else None
        if op.code == 4:
            alternate = self.label(size)
            self.emit(f"if s{size} == 0 {{ {self.jump(alternate, size)} }} "
                      f"else {{ pc = {literal(len(self.blocks)+1)}; }}", advance=False)
        else:
            self.emit()
        if loop:
            self.mark(loop)
        inner = (loop or end, *env)
        height = self.sequence(op.body, size, inner)
        result = size+int(end.result)
        require(height is None or height == result)
        if op.code == 4:
            if height is not None:
                self.emit(self.jump(end, height), advance=False)
            self.mark(alternate)
            height = self.sequence(op.otherwise, size, inner)
            require(height is None or height == result)
        self.mark(end)
        return result

    def call(self, op, size):
        index, = op.args
        if op.code == 0x10:
            require(index < len(self.program.functions))
            sig = self.program.functions[index].signature
        else:
            require(index < len(self.program.signatures))
            sig = self.program.signatures[index]
            size -= 1
        start = size-len(sig.params)
        require(start >= 0)
        args = tuple(f"s{i}" for i in range(start, size))
        assign = f"s{start} = " if sig.result != EMPTY else "let _ignored = "
        if op.code == 0x10:
            self.callees.add(index)
            self.emit(assign+invoke(index, args)+";")
        else:
            cases = []
            for i, f in enumerate(self.table):
                if f is None or self.program.functions[f].signature != sig:
                    continue
                require(len(cases) < 32)
                self.callees.add(f)
                cases.append(f"if s{size} == {literal(i)} {{ {assign}{invoke(f, args)}; }} else ")
            if cases:
                self.emit("".join(cases)+"{ return Fail::raise(7); }")
            else:
                self.emit("return Fail::raise(7);", advance=False)
        return start+int(sig.result != EMPTY)

    def sequence(self, body, size, env):
        for op in body:
            n = op.code
            top = f"s{size-1}"
            into = f"s{size}"
            if n == 0:
                self.emit("return Fail::raise(2);", advance=False)
                return None
            if n == 1:
                self.emit()
            elif n in (2, 3, 4):
                size = self.control(op, size, env)
            elif 0x0c <= n <= 0x0f:
                branches = op.args if n != 0x0f else (len(env)-1,)
                require(all(i < len(env) for i in branches))
                if n in (0x0d, 0x0e):
                    size -= 1
                    require(size >= 0)
                targets = [self.jump(env[i], size) for i in branches]
                if n == 0x0d:
                    self.emit(f"if {top} != 0 {{ {targets[0]} }} "
                              f"else {{ pc = {literal(len(self.blocks)+1)}; }}", advance=False)
                else:
                    parts = [f"if {top} == {literal(i)} {{ {target} }} else "
                             for i, target in enumerate(targets[:-1])]
                    tail = "{ "+targets[-1]+" }" if parts else targets[-1]
                    self.emit("".join(parts)+tail, advance=False)
                    return None
            elif n in (0x10, 0x11):
                size = self.call(op, size)
            elif n == 0x1a:
                self.emit()
                size -= 1
            elif n == 0x1b:
                size -= 2
                self.emit(f"if {top} == 0 {{ s{size-1} = s{size}; }}")
            elif n in (0x20, 0x21, 0x22):
                local, = op.args
                require(local < len(self.fn.locals)+len(self.fn.signature.params))
                if n == 0x20:
                    self.emit(f"{into} = v{local};")
                    size += 1
                else:
                    self.emit(f"v{local} = {top};")
                    size -= int(n == 0x21)
            elif n in (0x23, 0x41, 0x42):
                k, = op.args
                if n == 0x23:
                    require(k < len(self.program.globals))
                    k = self.program.globals[k]
                self.emit(f"{into} = {literal(k)};")
                size += 1
            elif n in READS:
                width, signed = READS[n]
                self.emit(f"{top} = load_bytes(in ram, inout budget, pages, {top}, "
                          f"{literal(op.args[1])}, {literal(width)}, {literal(signed)});")
            elif n in WRITES:
                size -= 2
                self.emit(f"store_bytes(inout ram, pages, s{size}, {literal(op.args[1])}, "
                          f"{literal(WRITES[n])}, {top});")
            elif n == 0x3f:
                self.emit(f"{into} = pages;")
                size += 1
            elif n == 0x40:
                self.emit(f"if {top} <= {literal(self.maximum)} -% pages {{ let old = pages; "
                          f"pages = pages +% {top}; {top} = old; }} else {{ {top} = 4294967295u64; }}")
            else:
                unary = n in (69, 80, 103, 104, 105, 121, 122, 123) or n >= 167
                size -= int(not unary)
                require(size > 0)
                dest = f"s{size-1}"
                rhs = "0u64" if unary else top
                self.emit(f"{dest} = calculate({literal(n)}, {dest}, {rhs});")
            require(0 <= size <= MAX_STACK)
            self.depth = max(size, self.depth)
        return size

    def function(self):
        sig = self.fn.signature
        end = self.label(0, sig.result)
        height = self.sequence(self.fn.body, 0, (end,))
        require(height is None or height == int(end.result))
        self.mark(end)
        self.depth = max(self.depth, int(end.result))
        # Resolve all internal labels before serializing the dispatch tree.
        def resolve(matched):
            return literal(self.targets[int(matched[1])])
        blocks = [re.sub(r"@([0-9]+)", resolve, s) for s in self.blocks]
        count = len(sig.params)
        params = ["inout ram: LinearMemory", "inout pages: u64", "inout budget: u64"]
        params.extend(f"arg{i}: u64" for i in range(count))
        lines = [f"fn guest{self.index}("+", ".join(params)+") -> u64 eff [Fail[u64]] {"]
        lines.extend(f"let mut v{i} = arg{i};" for i in range(count))
        lines.extend(f"let mut v{i+count} = 0u64;" for i in range(len(self.fn.locals)))
        lines.extend(f"let mut s{i} = 0u64;" for i in range(self.depth))
        if blocks:
            lines.extend(["let mut pc = 0u64;", f"while pc < {literal(len(blocks))} {{",
                          "if budget == 0 { return Fail::raise(1); }",
                          "budget = budget -% 1;", dispatch(blocks, 0, len(blocks)), "}"])
        lines.extend(["s0" if end.result else "0u64", "}"])
        return "\n".join(lines)


def translate(module, export="main", args=()):
    program = decode(module, export, args)
    require(sum(s.count for s in module.segments if not s.table) <= 2048)
    # Preserve overwritten and zero-filled bytes, without embedding strings.
    initial, table = module.initial()
    lines = [RUNTIME.read_text()]
    active, compiled = set(), {}

    def emit(index):
        require(index not in active and len(active) < 16)
        if index not in compiled:
            active.add(index)
            context = Lower(program, index, table, module.memory.maximum)
            fn = context.function()
            depth = 1+max((emit(c) for c in sorted(context.callees)), default=0)
            require(depth <= 16)
            lines.append(fn)
            active.remove(index)
            compiled[index] = depth
        return compiled[index]

    emit(program.entry)
    lines.extend(["fn run_guest() -> (u64, u64) eff [Fail[u64]] {",
                  "let mut ram = create_memory();",
                  f"let mut pages = {literal(module.memory.initial)};",
                  f"let mut budget = {literal(module.limits.fuel)};"])
    addresses = {i for s in module.segments if not s.table for i in range(s.offset, s.offset+s.count)}
    for i in sorted(addresses):
        if initial[i]:
            lines.append(f"store_bytes(inout ram, pages, {literal(i)}, 0u64, 1u64, {literal(initial[i])});")
    call = invoke(program.entry, map(literal, program.args))
    lines.extend([f"let answer = {call};", "(answer, budget)", "}",
                  "pub fn main() -> (u64, u64, u64) {",
                  "handle Fail[u64] in { run_guest() } with {",
                  "return result => { let (answer, remaining) = result; (0u64, answer, remaining) },",
                  "raise(reason, _) => (reason, 0u64, 0u64),", "}", "}"])
    text = ("\n".join(lines)+"\n").encode("ascii")
    require(len(text) <= 192 << 10)
    return text

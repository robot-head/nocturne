"""Bounded unsigned Vesper expression queries. Replay every reported witness."""
from dataclasses import dataclass
from functools import lru_cache
import re
from struct import pack, unpack

from local_library import load
from local_program import sources
from rv64 import ROOT

BINARY = ("&&", "||", "==", "!=", "<", "<=", ">", ">=", "+", "-", "*", "/", "%",
          "&", "|", "^", "+%", "-%", "*%")
# vesper-front::parse::precedence for the supported operators.
POWER = dict(zip(BINARY, (3, 2, 4, 4, 5, 5, 5, 5, 10, 10, 11, 11, 11, 8, 6, 7, 10, 10, 11),
                 strict=True))
NUMBER = re.compile(r"(0x[\da-fA-F](?:_?[\da-fA-F])*|0b[01](?:_?[01])*|[0-9](?:_?[0-9])*)(u8|u16|u32|u64)?", re.ASCII)


class Unsupported(ValueError):
    pass


def require(condition):
    if not condition:
        raise Unsupported("outside the unsigned contract profile")


@dataclass(frozen=True, slots=True)
class Verdict:
    status: str
    gates: int
    bindings: tuple[tuple[str, int], ...] = ()


@lru_cache(maxsize=1)
def engine():
    pkg = "atelier/goals"
    deps = tuple(p.parent for p in sources(pkg) if p.name == "Loom.toml" and p.parent != ROOT/pkg)
    return load(pkg, "obligations", {"solve": ("words", "u64", "word_buffer")}, deps)


class Circuit:
    def __init__(self, width, parameters):
        require(type(width) is int and width in (8, 16, 32, 64))
        self.width, self.mask = width, (1 << width)-1
        self.rows, self.names, self.sorts = [], [], []
        self.locals, self.functions = {}, {}
        for name in parameters:
            require(name not in self.locals and name.isidentifier())
            self.locals[name] = self.add(0, name=name)

    def add(self, op, a=0, b=0, *, name=None):
        require(len(self.rows) < 128)
        if op in (0, 25):
            require(name and len(self.names) < min(32, 512//self.width))
            self.names.append(name)
        if op == 1:
            require(0 <= a <= self.mask)
        elif op in (2, 3):
            require(self.sorts[a] and self.sorts[b])
        elif op in (4, 5):
            require(self.sorts[a] == self.sorts[b])
        elif 6 <= op <= 20:
            require(not self.sorts[a] and not self.sorts[b])
        elif op in (21, 24):
            require(self.sorts[a])
        elif op == 25:
            require(not self.sorts[a] and 0 <= b < 16)
        self.sorts.append(2 <= op <= 9 or 21 <= op <= 24)
        self.rows.append((op, a, b))
        return len(self.rows)-1

    def expression(self, tokens, *, functions=()):
        """Parse a complete token interval. Unsupported syntax never proves a goal."""
        require(0 < len(tokens) <= 256 and all(0 < len(t) <= 136 for t in tokens))
        pos = 0

        def read(minimum=0, depth=0):
            nonlocal pos
            require(depth <= 48 and pos < len(tokens))
            word = tokens[pos]
            pos += 1
            if word == "(":
                selected = read(0, depth+1)
                require(pos < len(tokens) and tokens[pos] == ")")
                pos += 1
            elif word == "!":
                selected = self.add(24, read(12, depth+1))
            elif word in ("true", "false"):
                selected = self.add(23, int(word == "true"))
            elif word in self.locals:
                selected = self.locals[word]
            elif word in functions:
                require(pos < len(tokens) and tokens[pos] == "(")
                pos += 1
                arg = read(0, depth+1)
                require(pos < len(tokens) and tokens[pos] == ")")
                pos += 1
                function = self.functions.setdefault(word, len(self.functions))
                selected = self.add(25, arg, function, name=f"{word}#{len(self.names)}")
            else:
                number = NUMBER.fullmatch(word)
                require(number and number[2] in (None, f"u{self.width}"))
                raw = number[1].replace("_", "")
                require(len(raw) <= 66)
                selected = self.add(1, int(raw, 0 if raw.startswith(("0x", "0b")) else 10))
            while pos < len(tokens) and POWER.get(tokens[pos], -1) >= minimum:
                op = tokens[pos]
                pos += 1
                rhs = read(POWER[op]+1, depth+1)
                selected = self.add(BINARY.index(op)+2, selected, rhs)
            return selected

        root = read()
        require(pos == len(tokens))
        return root

    def assume(self, test):
        self.add(21, test)

    def defined(self, test):
        return self.add(22, test)

    def _encode(self, op, a, b):
        # (x & y) & y and (x | y) | y. Reusing the joint term on both
        # wires preserves checked definedness and avoids a SAT search per
        # bit. Match by exact operand index, never a hash or a spelling.
        if op in (15, 16):
            if self.rows[a][0] == op and b in self.rows[a][1:]:
                b = a
            elif self.rows[b][0] == op and a in self.rows[b][1:]:
                a = b
        return pack("<3Q", op, a, b)

    def check(self, goal):
        require(0 <= goal < len(self.rows) and self.sorts[goal] and self.rows[goal][0] != 21)
        # Copy a bare variable or a previously built term to the final
        # position by conjoining true. Keep all path assumptions.
        if goal != len(self.rows)-1:
            self.add(2, goal, self.add(23, 1))
        data = b"".join(self._encode(*row) for row in self.rows)
        n = len(self.names)
        answer = bytearray(8*(n+1))
        status = engine().call("solve", data, self.width, answer)
        require(status in (1, 2, 3, 4))
        size, *values = unpack(f"<{n+1}Q", answer)
        require(size <= 65536 or status == 3)
        bindings = ()
        if status == 2:
            if not self._witness(values):
                raise RuntimeError("Sundance witness did not replay")
            bindings = tuple(zip(self.names, values, strict=True))
        return Verdict(("", "proved", "refuted", "unknown", "unreachable")[status], size, bindings)

    def _witness(self, model):
        """A Python integer interpreter independently checks the concrete assignment."""
        if len(model) != len(self.names) or any(x > self.mask for x in model):
            return False
        inputs = iter(model)
        values, apps = [], {}
        for op, a, b in self.rows:
            if op == 0:
                value = next(inputs)
            elif op == 1:
                value = a
            elif op == 21:
                if values[a] is not True:
                    return False
                value = True
            elif op == 22:
                value = values[a] is not None
            elif op == 23:
                value = bool(a)
            elif op == 24:
                value = None if values[a] is None else not values[a]
            elif op == 25:
                value = next(inputs)
                if values[a] is None:
                    value = None
                elif value != apps.setdefault((b, values[a]), value):
                    return False
            else:
                value = self._binary(op, values[a], values[b])
            values.append(value)
        return values[-1] is not True

    def _binary(self, op, a, b):
        if a is None:
            return None
        if op == 2:
            return a and b
        if op == 3:
            return a or b
        if b is None or (op in (13, 14) and b == 0):
            return None
        if op <= 9:
            return (a == b, a != b, a < b, a <= b, a > b, a >= b)[op-4]
        if op in (10, 11, 12, 18, 19, 20):
            value = (a+b, a-b, a*b)[op-(18 if op >= 18 else 10)]
            if op >= 18:
                return value & self.mask
            return value if 0 <= value <= self.mask else None
        if op == 13:
            return a//b
        if op == 14:
            return a % b
        return (a & b, a | b, a ^ b)[op-15]

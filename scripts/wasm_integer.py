"""Decode the integer core profile after full Wasm validation.

A fresh reader is bounded by each section and function body. The verified
back end receives only numeric IR. Guest strings can select an export but
are never identifiers or source snippets.
"""
from dataclasses import dataclass

from wasm_plan import Refused, require

I32, I64, EMPTY = 0x7f, 0x7e, 0x40
BITS = {I32: 32, I64: 64}
MAX_OPS = 384
MAX_CALLS = 32
MAX_STACK = 64
MAX_LOCALS = 32
MAX_DEPTH = 24
MAX_BYTES = 256 << 10


@dataclass(frozen=True)
class Signature:
    params: tuple
    result: int


@dataclass(frozen=True)
class Op:
    code: int
    args: tuple = ()
    body: tuple = ()
    otherwise: tuple = ()


@dataclass(frozen=True)
class Function:
    signature: Signature
    locals: tuple
    body: tuple


@dataclass(frozen=True)
class Program:
    signatures: tuple
    functions: tuple
    globals: tuple
    entry: int
    args: tuple


def word(value, kind):
    bits = BITS[kind]
    require(type(value) is int and -(1 << (bits-1)) <= value < 1 << bits)
    return value & ((1 << bits)-1)


class Reader:
    def __init__(self, data):
        self.data, self.i = data, 0

    def take(self, n):
        end = self.i+n
        require(0 <= n and end <= len(self.data))
        value, self.i = self.data[self.i:end], end
        return value

    def byte(self):
        return self.take(1)[0]

    def done(self):
        return self.i == len(self.data)

    def number(self, width=32, signed=False):
        value = 0
        for shift in range(0, width, 7):
            b = self.byte()
            value |= (b & 127) << shift
            if b < 128:
                if signed and b & 64:
                    value -= 1 << (shift+7)
                if signed:
                    require(-(1 << (width-1)) <= value < 1 << (width-1))
                else:
                    require(value < 1 << width)
                return value
        raise Refused()

    def count(self, maximum):
        n = self.number()
        require(n <= maximum)
        return range(n)

    def sub(self):
        return Reader(self.take(self.number()))

    def kind(self):
        value = self.byte()
        require(value in BITS)
        return value

    def signature(self):
        require(self.byte() == 0x60)
        params = tuple(self.kind() for _ in self.count(12))
        outputs = self.number()
        require(outputs in (0, 1))
        return Signature(params, self.kind() if outputs else EMPTY)

    def constant(self, op):
        kind = I32 if op == 0x41 else I64
        return word(self.number(BITS[kind], signed=True), kind)

    def global_value(self):
        kind = self.kind()
        require(self.byte() == 0)
        op = self.byte()
        require(op == (0x41 if kind == I32 else 0x42))
        value = self.constant(op)
        require(self.byte() == 0x0b)
        return value

    def expression(self, available, depth=0):
        require(depth <= MAX_DEPTH)
        body = []
        while True:
            code = self.byte()
            if code in (0x05, 0x0b):
                return tuple(body), code
            available[0] -= 1
            require(available[0] >= 0)
            if code in (2, 3, 4):
                ty = self.byte()
                require(ty in (I32, I64, EMPTY))
                inner, end = self.expression(available, depth+1)
                other = ()
                if end == 0x05:
                    require(code == 4)
                    other, end = self.expression(available, depth+1)
                require(end == 0x0b)
                body.append(Op(code, (ty,), inner, other))
            elif code in (0x0c, 0x0d, 0x10, 0x20, 0x21, 0x22, 0x23):
                body.append(Op(code, (self.number(),)))
            elif code == 0x0e:
                body.append(Op(code, tuple(self.number() for _ in self.count(32))+(self.number(),)))
            elif code == 0x11:
                index = self.number()
                require(self.number() == 0)
                body.append(Op(code, (index,)))
            elif 0x28 <= code <= 0x3e and code not in (0x2a, 0x2b, 0x38, 0x39):
                align, offset = self.number(), self.number()
                body.append(Op(code, (align, offset)))
            elif code in (0x3f, 0x40):
                require(self.byte() == 0)
                body.append(Op(code))
            elif code in (0x41, 0x42):
                body.append(Op(code, (self.constant(code),)))
            elif (code in (0, 1, 0x0f, 0x1a, 0x1b, 0xa7, 0xac, 0xad)
                  or 0x45 <= code <= 0x5a or 0x67 <= code <= 0x8a or 0xc0 <= code <= 0xc4):
                body.append(Op(code))
            else:
                raise Refused()

    def function(self, signature, available):
        local = []
        for _ in self.count(MAX_LOCALS):
            count, kind = self.number(), self.kind()
            require(len(local)+count+len(signature.params) <= MAX_LOCALS)
            local.extend([kind]*count)
        body, end = self.expression(available)
        require(end == 0x0b and self.done())
        return Function(signature, tuple(local), body)


def decode(module, export="main", args=()):
    require(len(module.data) <= MAX_BYTES and type(export) is str and len(export) <= 128)
    require(type(args) is tuple)
    remaining = [MAX_OPS]
    src = Reader(module.data[8:])
    entry, signatures, declared, globals_, funcs = None, (), (), (), ()
    while not src.done():
        section, data = src.byte(), src.sub()
        if section == 1:
            signatures = tuple(data.signature() for _ in data.count(64))
        elif section == 3:
            declared = tuple(data.number() for _ in data.count(MAX_CALLS))
            require(all(i < len(signatures) for i in declared))
        elif section == 6:
            globals_ = tuple(data.global_value() for _ in data.count(MAX_LOCALS))
        elif section == 7:
            for _ in data.count(256):
                name, kind, index = data.sub().data, data.byte(), data.number()
                if name == export.encode() and kind == 0:
                    entry = index
        elif section == 10:
            require(data.number() == len(declared))
            funcs = tuple(data.sub().function(signatures[i], remaining) for i in declared)
        else:
            continue
        require(data.done())
    require(len(funcs) == module.functions and entry is not None and entry < len(funcs))
    sig = funcs[entry].signature
    require(sig.result != EMPTY and len(sig.params) == len(args))
    values = tuple(word(v, k) for v, k in zip(args, sig.params, strict=True))
    return Program(signatures, funcs, globals_, entry, values)
